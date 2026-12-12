"""Integration tests for api/domains/stories/crud/grouping.py: what the
"same story?" check shows of each candidate story. Real Postgres."""

from sqlalchemy import select

from api.domains.stories.crud.grouping import select_match_candidates
from api.domains.stories.crud.updates import (
    insert_update_into_story,
    update_story_title,
)
from infrastructure.models.news import StoryUpdate
from tests.integration.api.story_helpers import StoryWorld


async def _story_of(db, update_id) -> str:
    return await db.scalar(
        select(StoryUpdate.story_id).where(StoryUpdate.id == update_id)
    )


async def test_candidates_show_the_title_and_latest_updates_newest_first(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Match Tag")
    first = await world.group(
        "Board meets",
        tag,
        [await world.entry(tag, hours_old=50, title="Nvidia board meets")],
    )
    story_id = await _story_of(db_session, first)
    await update_story_title(story_id, "Jensen Huang scandal at Nvidia", db_session)
    headless = await world.entry(tag, hours_old=20, title="Huang under pressure")
    await insert_update_into_story(story_id, "", tag, [headless], db_session)
    latest = await world.entry(tag, hours_old=2, title="Huang resigns")
    await insert_update_into_story(
        story_id, "Huang resigns as CEO", tag, [latest], db_session
    )
    alone = await world.entry(tag, title="Fed raises rates")

    candidates = await select_match_candidates(
        [alone, "missing", story_id], 2, db_session
    )

    assert [c.story_id for c in candidates] == [alone, story_id]
    assert candidates[0].title is None
    assert candidates[0].update_headlines == ["Fed raises rates"]
    assert candidates[1].title == "Jensen Huang scandal at Nvidia"
    # Only the 2 latest updates; the headless one is named by its article.
    assert candidates[1].update_headlines == [
        "Huang resigns as CEO",
        "Huang under pressure",
    ]


async def test_no_story_ids_select_nothing(db_session):
    assert await select_match_candidates([], 3, db_session) == []
