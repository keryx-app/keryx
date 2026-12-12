"""Integration tests for api/domains/stories/crud/split.py: finding big
stories, reading their updates, and moving updates into a new story. Real
Postgres."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from api.domains.stories.crud.grouping import set_news_entry_embedding
from api.domains.stories.crud.overview import update_story_overview
from api.domains.stories.crud.split import (
    clear_story_overview,
    move_updates_to_new_story,
    select_split_updates,
    select_stories_to_split,
)
from api.domains.stories.crud.updates import insert_update_into_story
from infrastructure.models.news import Story, StoryUpdate
from tests.integration.api.story_helpers import StoryWorld


async def _story_with_updates(world, tag, hours: list[float]) -> tuple[str, list[str]]:
    """A story with one update per entry in `hours` (hours old), oldest
    first. Returns the story id and its update ids."""
    first_entry = await world.entry(tag, hours_old=hours[0], title="Update 0")
    first = await world.group("Update 0", tag, [first_entry])
    story_id = await world.db.scalar(
        select(StoryUpdate.story_id).where(StoryUpdate.id == first)
    )
    update_ids = [first]
    for index, hours_old in enumerate(hours[1:], start=1):
        entry = await world.entry(tag, hours_old=hours_old, title=f"Update {index}")
        update_ids.append(
            await insert_update_into_story(story_id, "", tag, [entry], world.db)
        )
    return story_id, update_ids


async def test_finds_active_stories_with_enough_updates_biggest_first(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Split Tag")
    big, _ = await _story_with_updates(world, tag, [9, 8, 7, 6])
    medium, _ = await _story_with_updates(world, tag, [5, 4, 3])
    await _story_with_updates(world, tag, [2, 1])
    stale, _ = await _story_with_updates(world, tag, [900, 800, 700])

    since = datetime.now(UTC) - timedelta(days=14)
    found = await select_stories_to_split(since, 3, db_session)

    assert found == [big, medium]
    assert stale not in found


async def test_reads_updates_oldest_first_with_titles_and_embeddings(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Split Tag")
    story_id, update_ids = await _story_with_updates(world, tag, [5, 2])
    extra = await world.entry(tag, hours_old=1, title="Newest in update 0")
    await insert_update_into_story(story_id, "", tag, [extra], db_session)
    embedded = await world.entry(tag, hours_old=3, title="Embedded")
    await set_news_entry_embedding(embedded, [1.0, 0.0], db_session)
    second = await insert_update_into_story(
        story_id, "Second", tag, [embedded], db_session
    )

    updates = await select_split_updates(story_id, db_session)

    assert [u.id for u in updates][0] == update_ids[0]
    by_id = {u.id: u for u in updates}
    assert by_id[update_ids[0]].headline == "Update 0"
    assert by_id[second].embeddings == [[1.0, 0.0]]
    assert by_id[update_ids[1]].embeddings == []
    assert all(u.article_titles for u in updates)


async def test_moves_updates_into_a_new_story_and_refreshes_activity(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Split Tag")
    story_id, update_ids = await _story_with_updates(world, tag, [30, 20, 10, 1])

    new_id = await move_updates_to_new_story(update_ids[2:], tag, db_session)

    db_session.expire_all()
    moved = await db_session.execute(
        select(StoryUpdate.id, StoryUpdate.story_id).where(
            StoryUpdate.id.in_(update_ids)
        )
    )
    story_of = dict(moved.all())
    assert [story_of[u] for u in update_ids] == [story_id, story_id, new_id, new_id]
    stories = {
        s.id: s
        for s in (
            await db_session.execute(
                select(Story).where(Story.id.in_([story_id, new_id]))
            )
        ).scalars()
    }
    # The old story's activity drops to its newest remaining update.
    assert stories[new_id].last_activity_at > stories[story_id].last_activity_at
    assert stories[new_id].created_at < stories[new_id].last_activity_at
    assert stories[new_id].tag_id == tag


async def test_clears_the_overview(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Split Tag")
    story_id, _ = await _story_with_updates(world, tag, [3, 2, 1])
    await update_story_overview(story_id, "Old TLDR.", 3, db_session)

    await clear_story_overview(story_id, db_session)

    db_session.expire_all()
    story = await db_session.get(Story, story_id)
    assert (story.tldr, story.overview_update_count) == (None, None)
