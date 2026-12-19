"""Integration tests for re-embedding and re-matching stored articles
(api/domains/stories/service/rematch.py) against a real database. Only the
Voyage and Claude calls are mocked."""

from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from api.domains.stories.crud.grouping import set_news_entry_embeddings
from api.domains.stories.crud.updates import insert_update_into_story
from api.domains.stories.service.grouping import load_candidate_pool
from api.domains.stories.service.rematch import (
    reembed_news_entries,
    rematch_news_entry,
)
from infrastructure.models.news import NewsEntryModel, StoryUpdate
from tests.fakes import FakeEmbeddingClient, use_embedding_client
from tests.integration.api.domains.stories.service.test_grouping import (
    _entries,
    _group,
    _placement,
)

_STORY = [1.0, 0.0, 0.0]
_ELSEWHERE = [0.0, 0.0, 1.0]


async def _rematch(db, entry_ids: list[str]) -> list[str]:
    """Re-matches `entry_ids` in order against one fresh pool, as the
    script does once every article has been re-embedded."""
    pool = await load_candidate_pool(db)
    moved: list[str] = []
    with patch(
        "api.domains.stories.service.grouping.generate_group_title",
        AsyncMock(return_value="Jet down near Hormuz"),
    ):
        for entry_id in entry_ids:
            moved += await rematch_news_entry(entry_id, db, pool)
    return moved


async def test_a_lone_article_that_now_matches_joins_the_story(db_session):
    a1, a2, lone = await _entries(db_session, [("a1", "T"), ("a2", "T"), ("x", "T")])
    await _group(db_session, {a1: _STORY, a2: _STORY, lone: _ELSEWHERE}, [a1, a2, lone])
    await set_news_entry_embeddings({lone: _STORY}, db_session)

    moved = await _rematch(db_session, [a1, a2, lone])

    assert moved == [lone]
    placed = await _placement(db_session, [a1, a2, lone])
    assert placed[0] == placed[1] == placed[2]


async def test_a_split_off_story_merges_and_every_update_is_kept(db_session):
    a1, a2, a3, b1, b2 = await _entries(
        db_session,
        [("a1", "T"), ("a2", "T"), ("a3", "T"), ("b1", "T"), ("b2", "T")],
    )
    await _group(
        db_session,
        {a1: _STORY, a2: _STORY, a3: _STORY, b1: _ELSEWHERE, b2: _ELSEWHERE},
        [a1, a2, a3, b1, b2],
    )
    # The splitter gave story A a second development, holding a3.
    [(first_update, story_a)] = await _placement(db_session, [a1])
    tag_id = (
        await db_session.execute(
            select(StoryUpdate.tag_id).where(StoryUpdate.id == first_update)
        )
    ).scalar_one()
    later_update = await insert_update_into_story(
        story_a, "Pilot rescued", tag_id, [a3], db_session
    )
    await set_news_entry_embeddings({b1: _STORY, b2: _STORY}, db_session)
    before = await _placement(db_session, [a1, a3, b1, b2])

    moved = await _rematch(db_session, [a1, a2, a3, b1, b2])

    assert moved == []
    after = await _placement(db_session, [a1, a3, b1, b2])
    assert {story for _, story in after} == {story_a}
    # Nobody changed update: the updates moved into story A whole.
    assert [update for update, _ in after] == [update for update, _ in before]
    assert after[1][0] == later_update


async def test_articles_that_match_only_their_own_story_change_nothing(db_session):
    a1, a2, b1 = await _entries(db_session, [("a1", "T"), ("a2", "T"), ("b1", "T")])
    await _group(db_session, {a1: _STORY, a2: _STORY, b1: _ELSEWHERE}, [a1, a2, b1])
    before = await _placement(db_session, [a1, a2, b1])

    moved = await _rematch(db_session, [a1, a2, b1])

    assert moved == []
    assert await _placement(db_session, [a1, a2, b1]) == before


async def test_reembed_stores_embeddings_built_from_headline_and_summary(
    db_session,
):
    [entry_id] = await _entries(db_session, [("a1", "T")])
    await db_session.execute(
        NewsEntryModel.__table__.update()
        .where(NewsEntryModel.id == entry_id)
        .values(summary="The pilot was rescued.")
    )
    await db_session.commit()
    embedder = FakeEmbeddingClient()
    embedder.embed_many.return_value = [[0.5, 0.5, 0.0]]
    embed = embedder.embed_many

    with use_embedding_client(embedder):
        await reembed_news_entries([entry_id], db_session)

    embed.assert_awaited_once_with(["Headline a1\nThe pilot was rescued."])
    db_session.expire_all()
    stored = (
        await db_session.execute(
            select(NewsEntryModel.embedding).where(NewsEntryModel.id == entry_id)
        )
    ).scalar_one()
    assert stored == [0.5, 0.5, 0.0]
    assert (await db_session.execute(select(StoryUpdate.id))).all() == []
