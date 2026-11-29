"""Integration tests for PUT/DELETE /users/me/entities: a rule change rebuilds
the reader's feed cache straight away. The router does the rebuild after the
users-domain call; real ASGI app + real Postgres."""

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from api.domains.stories.crud.updates import insert_missing_story_updates
from api.main import app
from infrastructure.models.user import UserFeedItem
from tests.integration.api.story_helpers import StoryWorld

ENTITIES_URL = "/users/me/entities"


@pytest.fixture(autouse=True)
def no_story_text_requests():
    """The settings refresh asks Inngest for story texts; keep it offline."""
    with patch("api.domains.ranking.service.feed.request_story_texts", AsyncMock()):
        yield


async def feed_of(db, user_id) -> list[str]:
    result = await db.execute(
        select(UserFeedItem.story_update_id)
        .where(UserFeedItem.user_id == user_id)
        .order_by(UserFeedItem.rank)
    )
    return [row[0] for row in result.all()]


async def put_rule(entity_id: str, rule: str) -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.put(f"{ENTITIES_URL}/{entity_id}", json={"rule": rule})
    assert response.status_code == 200, response.text


async def delete_rule(entity_id: str) -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.delete(f"{ENTITIES_URL}/{entity_id}")
    assert response.status_code == 204, response.text


async def test_muting_and_unmuting_an_entity_updates_the_feed(
    db_session, authenticated_user
):
    world = StoryWorld(db_session)
    tag = await world.tag("Rule Politics")
    muted_story = await world.entry(tag)
    other_story = await world.entry(tag)
    entity = await world.link_entity(muted_story, "Muted Person")
    await insert_missing_story_updates(db_session)

    await put_rule(entity, "mute")
    assert await feed_of(db_session, authenticated_user.id) == [other_story]

    await delete_rule(entity)
    assert set(await feed_of(db_session, authenticated_user.id)) == {
        muted_story,
        other_story,
    }


async def test_following_an_entity_moves_its_story_up(db_session, authenticated_user):
    world = StoryWorld(db_session)
    tag = await world.tag("Rule Politics")
    followed_story = await world.entry(tag, hours_old=10)
    fresher_story = await world.entry(tag, hours_old=1)
    entity = await world.link_entity(followed_story, "Formula 1")
    await insert_missing_story_updates(db_session)

    await put_rule(entity, "follow")

    assert await feed_of(db_session, authenticated_user.id) == [
        followed_story,
        fresher_story,
    ]
