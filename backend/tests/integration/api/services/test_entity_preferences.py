"""Integration tests for api/services/entity_preferences.py: a rule change
rebuilds the reader's feed cache straight away."""

from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select

from api.crud.stories import insert_missing_story_updates
from api.services.entity_preferences import clear_entity_rule, set_entity_rule
from infrastructure.models.user import EntityRule, UserFeedItem
from tests.integration.api.briefing_helpers import BriefingWorld


@pytest.fixture(autouse=True)
def no_story_text_requests():
    """The settings refresh asks Inngest for story texts; keep it offline."""
    with patch("api.services.briefings.request_story_texts", AsyncMock()):
        yield


async def feed_of(db, user_id) -> list[str]:
    result = await db.execute(
        select(UserFeedItem.story_update_id)
        .where(UserFeedItem.user_id == user_id)
        .order_by(UserFeedItem.rank)
    )
    return [row[0] for row in result.all()]


async def test_muting_and_unmuting_an_entity_updates_the_feed(db_session, test_user):
    world = BriefingWorld(db_session)
    tag = await world.tag("Rule Politics")
    muted_story = await world.entry(tag)
    other_story = await world.entry(tag)
    entity = await world.link_entity(muted_story, "Muted Person")
    await insert_missing_story_updates(db_session)

    await set_entity_rule(test_user.id, entity, EntityRule.MUTE, db_session)
    assert await feed_of(db_session, test_user.id) == [other_story]

    assert await clear_entity_rule(test_user.id, entity, db_session) is True
    assert set(await feed_of(db_session, test_user.id)) == {muted_story, other_story}


async def test_following_an_entity_moves_its_story_up(db_session, test_user):
    world = BriefingWorld(db_session)
    tag = await world.tag("Rule Politics")
    followed_story = await world.entry(tag, hours_old=10)
    fresher_story = await world.entry(tag, hours_old=1)
    entity = await world.link_entity(followed_story, "Formula 1")
    await insert_missing_story_updates(db_session)

    await set_entity_rule(test_user.id, entity, EntityRule.FOLLOW, db_session)

    assert await feed_of(db_session, test_user.id) == [followed_story, fresher_story]
