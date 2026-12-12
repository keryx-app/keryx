"""Integration test for applying a story split
(api/domains/stories/service/split.py) against a real database. The title
and overview calls to Claude are mocked."""

from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from api.domains.stories.crud.updates import insert_update_into_story
from api.domains.stories.service.split import SplitPlan, apply_story_split
from infrastructure.models.news import Story, StoryUpdate
from tests.integration.api.story_helpers import StoryWorld


async def test_apply_splits_a_story_and_retitles_both_parts(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Split Tag")
    first = await world.group(
        "Huang testifies", tag, [await world.entry(tag, hours_old=50)]
    )
    story_id = await db_session.scalar(
        select(StoryUpdate.story_id).where(StoryUpdate.id == first)
    )
    nvidia = await insert_update_into_story(
        story_id,
        "Huang rehired",
        tag,
        [await world.entry(tag, hours_old=40)],
        db_session,
    )
    fed = [
        await insert_update_into_story(
            story_id, headline, tag, [await world.entry(tag, hours_old=h)], db_session
        )
        for headline, h in [("Fed signals hike", 30), ("Fed raises rates", 20)]
    ]
    plan = SplitPlan(story_id=story_id, groups=[[first, nvidia], fed])

    with (
        patch(
            "api.domains.stories.service.split.generate_group_title",
            AsyncMock(side_effect=["Jensen Huang scandal", "Fed rate hike"]),
        ),
        patch(
            "api.domains.stories.service.split.write_story_overview",
            AsyncMock(return_value=False),
        ),
    ):
        [new_id] = await apply_story_split(plan, db_session)

    db_session.expire_all()
    titles = dict((await db_session.execute(select(Story.id, Story.title))).all())
    assert titles[story_id] == "Jensen Huang scandal"
    assert titles[new_id] == "Fed rate hike"
    rows = await db_session.execute(select(StoryUpdate.id, StoryUpdate.story_id))
    story_of = dict(rows.all())
    assert story_of[first] == story_of[nvidia] == story_id
    assert story_of[fed[0]] == story_of[fed[1]] == new_id
