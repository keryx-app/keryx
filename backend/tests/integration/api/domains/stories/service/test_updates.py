"""Integration tests for splitting stories into updates
(api/domains/stories/service/updates.py) against a real database. Only the Claude
call is mocked."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.stories.crud.updates import insert_story_update, merge_stories
from api.domains.stories.rules.update_rules import (
    ArticleAssignment,
    NewUpdate,
    StoryUpdateDecision,
)
from api.domains.stories.service.updates import (
    assign_story_updates,
    find_stories_to_assign,
)
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import FeedType, NewsEntryModel, Story, StoryUpdate


async def _entries(db, days: list[int]) -> tuple[str, list[str]]:
    category = await insert_tag_category("Business", db)
    tag = await insert_tag("Tech", category.id, db)
    source = await insert_news_source("Reuters", False, db)
    feed = await insert_news_feed(
        "Reuters", "https://example.com/feed.xml", FeedType.RSS, source.id, db
    )
    await insert_news_entries(
        [
            NewsItem(
                title=f"Nvidia story day {day}",
                link=f"https://example.com/{day}",
                pub_date=f"2026-11-{day:02d}T00:00:00Z",
                external_id=f"ext-{day}",
            )
            for day in days
        ],
        feed.id,
        db,
    )
    ids = []
    for day in days:
        [entry_id] = await select_news_entry_ids_by_external_ids([f"ext-{day}"], db)
        await set_news_entry_tag(entry_id, tag.id, db)
        ids.append(entry_id)
    return tag.id, ids


def _decision(**kwargs) -> AsyncMock:
    return AsyncMock(return_value=StoryUpdateDecision(**kwargs))


async def _updates_by_entry(db, entry_ids):
    db.expire_all()
    rows = await db.execute(
        select(NewsEntryModel.id, NewsEntryModel.story_update_id).where(
            NewsEntryModel.id.in_(entry_ids)
        )
    )
    by_id = dict(rows.all())
    return [by_id[entry_id] for entry_id in entry_ids]


async def test_a_new_development_becomes_a_new_update_and_titles_the_story(
    db_session,
):
    tag_id, ids = await _entries(db_session, [20, 21, 25, 26])
    # Story matching put the new articles (25, 26) in the latest update.
    story_id = await insert_story_update("Huang resigns", tag_id, ids, db_session)
    new = ids[2:]
    decide = _decision(
        assignments=[
            ArticleAssignment(article=1, update="N1"),
            ArticleAssignment(article=2, update="N1"),
        ],
        new_updates=[NewUpdate(key="N1", headline="Huang rejoins Nvidia as CEO")],
        story_title="Jensen Huang scandal at Nvidia",
    )

    assert await find_stories_to_assign(new, db_session) == {story_id: sorted(new)}
    with patch("api.domains.stories.service.updates.decide_story_updates", decide):
        await assign_story_updates(story_id, new, db_session)

    placed = await _updates_by_entry(db_session, ids)
    assert placed[0] == placed[1] == story_id
    assert placed[2] == placed[3] != story_id
    new_update = (
        await db_session.execute(select(StoryUpdate).where(StoryUpdate.id == placed[2]))
    ).scalar_one()
    assert new_update.story_id == story_id
    assert new_update.headline == "Huang rejoins Nvidia as CEO"
    story = (
        await db_session.execute(select(Story).where(Story.id == story_id))
    ).scalar_one()
    assert story.title == "Jensen Huang scandal at Nvidia"


async def test_more_coverage_of_an_older_development_moves_back_to_it(db_session):
    tag_id, ids = await _entries(db_session, [20, 23, 24, 26])
    first = await insert_story_update("Huang resigns", tag_id, ids[:1], db_session)
    second = await insert_story_update("Senators react", tag_id, ids[1:], db_session)
    await merge_stories(first, [second], db_session)
    decide = _decision(
        assignments=[ArticleAssignment(article=1, update="U1")],
        story_title="Jensen Huang scandal at Nvidia",
    )

    with patch("api.domains.stories.service.updates.decide_story_updates", decide):
        await assign_story_updates(first, [ids[3]], db_session)

    assert await _updates_by_entry(db_session, ids) == [first, second, second, first]
    prompt = decide.await_args.args[0]
    assert "U1 (2026-11-20): Huang resigns" in prompt
    assert "U2 (2026-11-24): Senators react" in prompt
    assert "1. [Reuters, 2026-11-26] Nvidia story day 26" in prompt


async def test_resplit_replays_a_story_day_by_day(db_session):
    from api.domains.stories.service.resplit import (
        find_stories_to_resplit,
        resplit_story,
    )

    tag_id, ids = await _entries(db_session, [20, 21, 23, 24])
    story_id = await insert_story_update("Everything", tag_id, ids, db_session)
    prompts: list[str] = []

    async def decide(prompt):
        prompts.append(prompt)
        # Day 21 is more coverage of day 20; day 23 is a new development;
        # day 24 covers day 23's development.
        if len(prompts) == 1:
            return StoryUpdateDecision(
                assignments=[ArticleAssignment(article=1, update="U1")]
            )
        if len(prompts) == 2:
            return StoryUpdateDecision(
                assignments=[ArticleAssignment(article=1, update="N1")],
                new_updates=[NewUpdate(key="N1", headline="Huang rejoins")],
                story_title="Jensen Huang scandal at Nvidia",
            )
        return StoryUpdateDecision(
            assignments=[ArticleAssignment(article=1, update="U2")]
        )

    assert await find_stories_to_resplit(
        datetime(2026, 12, 1, tzinfo=UTC), db_session
    ) == [story_id]
    with (
        patch("api.domains.stories.service.updates.decide_story_updates", decide),
        patch(
            "api.domains.stories.service.resplit.generate_group_title",
            AsyncMock(return_value="Huang resigns"),
        ),
    ):
        created = await resplit_story(story_id, db_session)

    assert created == 1
    placed = await _updates_by_entry(db_session, ids)
    assert placed[0] == placed[1] == story_id
    assert placed[2] == placed[3] != story_id
    # Each call only saw what had happened by then.
    assert "day 23" not in prompts[0]
    assert "day 24" not in prompts[1]
    assert "U2 (2026-11-23): Huang rejoins" in prompts[2]
    db_session.expire_all()
    original = (
        await db_session.execute(select(StoryUpdate).where(StoryUpdate.id == story_id))
    ).scalar_one()
    assert original.headline == "Huang resigns"
    story = (
        await db_session.execute(select(Story).where(Story.id == story_id))
    ).scalar_one()
    assert story.title == "Jensen Huang scandal at Nvidia"
    assert (
        await find_stories_to_resplit(datetime(2026, 12, 1, tzinfo=UTC), db_session)
        == []
    )
