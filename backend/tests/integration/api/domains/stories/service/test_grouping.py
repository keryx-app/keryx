"""Integration tests for story matching (api/domains/stories/service/grouping.py)
against a
real database. Only the Voyage embedding and the Claude headline and
"same story?" calls are mocked."""

import re
from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
    set_news_entries_classification_status,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.stories.rules.match_rules import MatchDecision
from api.domains.stories.service.grouping import group_news_entry, load_candidate_pool
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import (
    ClassificationStatus,
    FeedType,
    NewsEntryModel,
    Story,
    StoryUpdate,
)
from tests.fakes import FakeEmbeddingClient, use_embedding_client

_NVIDIA = [1.0, 0.0, 0.0]
_NVIDIA_CLOSE = [0.95, 0.31, 0.0]  # cosine ~0.95 with _NVIDIA
_UNRELATED = [0.0, 0.0, 1.0]


async def _entries(db, specs: list[tuple[str, str]]) -> list[str]:
    """Inserts one CLASSIFIED entry per `(external_id, tag_title)` and
    returns their ids in order. Tags are created as needed."""
    category = await insert_tag_category("News", db)
    tags: dict[str, str] = {}
    source = await insert_news_source("Source", False, db)
    feed = await insert_news_feed(
        "Feed", "https://example.com/feed.xml", FeedType.RSS, source.id, db
    )
    await insert_news_entries(
        [
            NewsItem(
                title=f"Headline {external_id}",
                link=f"https://example.com/{external_id}",
                pub_date="2026-11-20T00:00:00Z",
                external_id=external_id,
            )
            for external_id, _ in specs
        ],
        feed.id,
        db,
    )
    ids = []
    for external_id, tag_title in specs:
        if tag_title not in tags:
            tags[tag_title] = (await insert_tag(tag_title, category.id, db)).id
        [entry_id] = await select_news_entry_ids_by_external_ids([external_id], db)
        await set_news_entry_tag(entry_id, tags[tag_title], db)
        ids.append(entry_id)
    await set_news_entries_classification_status(
        ids, ClassificationStatus.CLASSIFIED, "claude-haiku-4-5", db
    )
    return ids


def _confirm_all(prompt: str) -> MatchDecision:
    return MatchDecision(stories=re.findall(r"^(S\d+):", prompt, re.MULTILINE))


async def _group(
    db,
    embeddings: dict[str, list[float]],
    entry_ids: list[str],
    decide=_confirm_all,
):
    """Groups `entry_ids` in order, sharing one pool, as one Inngest step
    would. `decide` answers the "same story?" call; by default it confirms
    every candidate."""
    pending = iter([embeddings[entry_id] for entry_id in entry_ids])
    embedder = FakeEmbeddingClient()
    embedder.embed.side_effect = lambda _text: next(pending)
    with (
        patch(
            "api.domains.stories.service.grouping.decide_story_match",
            AsyncMock(side_effect=decide),
        ),
        use_embedding_client(embedder),
        patch(
            "api.domains.stories.service.grouping.generate_group_title",
            AsyncMock(return_value="Nvidia CEO scandal"),
        ),
    ):
        pool = await load_candidate_pool(db)
        for entry_id in entry_ids:
            await group_news_entry(entry_id, db, pool)


async def _placement(db, entry_ids):
    db.expire_all()
    rows = await db.execute(
        select(NewsEntryModel.id, StoryUpdate.id, StoryUpdate.story_id)
        .join(StoryUpdate, StoryUpdate.id == NewsEntryModel.story_update_id)
        .where(NewsEntryModel.id.in_(entry_ids))
    )
    by_entry = {entry: (update, story) for entry, update, story in rows.all()}
    return [by_entry.get(entry_id) for entry_id in entry_ids]


async def test_matching_articles_join_one_update_across_tags(db_session):
    business, politics, sport = await _entries(
        db_session, [("a", "Business"), ("b", "Politics"), ("c", "Sport")]
    )

    await _group(
        db_session,
        {business: _NVIDIA, politics: _NVIDIA_CLOSE, sport: _UNRELATED},
        [business, politics, sport],
    )

    placed = await _placement(db_session, [business, politics, sport])
    assert placed[0] == placed[1]
    assert placed[2] != placed[0]
    update = (
        await db_session.execute(
            select(StoryUpdate).where(StoryUpdate.id == placed[0][0])
        )
    ).scalar_one()
    assert update.headline == "Nvidia CEO scandal"
    stories = (await db_session.execute(select(Story.id))).scalars().all()
    assert len(stories) == 2


async def test_a_later_article_joins_the_existing_story_in_a_new_step(db_session):
    first, second, third = await _entries(
        db_session, [("a", "Business"), ("b", "Business"), ("c", "Politics")]
    )
    await _group(db_session, {first: _NVIDIA, second: _NVIDIA}, [first, second])

    await _group(db_session, {third: _NVIDIA_CLOSE}, [third])

    placed = await _placement(db_session, [first, second, third])
    assert placed[0] == placed[1] == placed[2]


async def test_an_article_bridging_two_stories_merges_them(db_session):
    a1, a2, b1, b2, bridge = await _entries(
        db_session,
        [("a1", "T"), ("a2", "T"), ("b1", "T"), ("b2", "T"), ("bridge", "T")],
    )
    story_a = [1.0, 0.0, 0.0]
    story_b = [0.6, 0.8, 0.0]  # cosine 0.6 with story_a: separate stories
    between = [0.9, 0.44, 0.0]  # >= 0.85 with both
    await _group(
        db_session,
        {a1: story_a, a2: story_a, b1: story_b, b2: story_b},
        [a1, a2, b1, b2],
    )
    before = await _placement(db_session, [a1, b1])
    assert before[0][1] != before[1][1]

    await _group(db_session, {bridge: between}, [bridge])

    after = await _placement(db_session, [a1, a2, b1, b2, bridge])
    assert len({story for _, story in after}) == 1
    # The merged stories keep their own updates.
    assert after[0][0] == after[1][0]
    assert after[2][0] == after[3][0]
    assert after[0][0] != after[2][0]


async def test_an_article_confirmed_for_one_story_does_not_merge_the_other(
    db_session,
):
    a1, a2, b1, b2, bridge = await _entries(
        db_session,
        [("a1", "T"), ("a2", "T"), ("b1", "T"), ("b2", "T"), ("bridge", "T")],
    )
    story_a = [1.0, 0.0, 0.0]
    story_b = [0.6, 0.8, 0.0]
    between = [0.9, 0.44, 0.0]  # >= 0.85 with both
    await _group(
        db_session,
        {a1: story_a, a2: story_a, b1: story_b, b2: story_b},
        [a1, a2, b1, b2],
    )
    [(_, story_a_id), (_, story_b_id)] = await _placement(db_session, [a1, b1])
    seen: list[str] = []

    def only_story_b(prompt: str) -> MatchDecision:
        # Candidates are ranked by score: story A (0.90) is S1, story B
        # (0.89) is S2.
        seen.append(prompt)
        return MatchDecision(stories=["S2"])

    await _group(db_session, {bridge: between}, [bridge], decide=only_story_b)

    after = await _placement(db_session, [a1, b1, bridge])
    assert after[0][1] == story_a_id
    assert after[1][1] == story_b_id
    assert after[2][1] == story_b_id
    assert re.findall(r"^(S\d+):", seen[0], re.MULTILINE) == ["S1", "S2"]


async def test_a_rejected_article_starts_its_own_story(db_session):
    first, second = await _entries(db_session, [("a", "T"), ("b", "T")])
    await _group(db_session, {first: _NVIDIA}, [first])

    await _group(
        db_session,
        {second: _NVIDIA_CLOSE},
        [second],
        decide=lambda _prompt: MatchDecision(stories=[]),
    )

    placed = await _placement(db_session, [first, second])
    assert placed[0][1] != placed[1][1]
