"""Integration tests for GET/PUT/DELETE /users/me/entities
(routers/users_me). Real ASGI app + real Postgres (see
tests/integration/api/conftest.py for `authenticated_user`). The `db_session`
fixture deletes every entity, which cascades into `user_entity_preferences`.
"""

from datetime import datetime
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from api.domains.stories.crud.updates import insert_missing_story_updates
from api.domains.taxonomy.crud.entities import get_or_create_entities
from api.domains.users.crud.entity_preferences import (
    select_entity_preferences,
    upsert_entity_preference,
)
from api.main import app
from infrastructure.models.user import EntityRule, UserFeedItem
from tests.integration.api.story_helpers import StoryWorld

ENTITIES_URL = "/users/me/entities"


@pytest.fixture(autouse=True)
def no_story_text_requests():
    """The settings refresh asks Inngest for story texts; keep it offline."""
    with patch("api.domains.ranking.service.feed.request_story_texts", AsyncMock()):
        yield


@pytest.fixture
async def entity_ids(db_session) -> dict[str, str]:
    return await get_or_create_entities(["NATO", "Brexit"], db_session)


async def get_entities() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(ENTITIES_URL)


async def put_entity(entity_id: str, payload: dict) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.put(f"{ENTITIES_URL}/{entity_id}", json=payload)


async def delete_entity(entity_id: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.delete(f"{ENTITIES_URL}/{entity_id}")


# --- auth -----------------------------------------------------------------


async def test_get_returns_401_when_unauthenticated():
    assert (await get_entities()).status_code == 401


async def test_put_returns_401_when_unauthenticated(entity_ids):
    response = await put_entity(entity_ids["NATO"], {"rule": "follow"})

    assert response.status_code == 401


async def test_delete_returns_401_when_unauthenticated(entity_ids):
    assert (await delete_entity(entity_ids["NATO"])).status_code == 401


# --- GET ------------------------------------------------------------------


async def test_get_returns_an_empty_list_without_rules(authenticated_user):
    response = await get_entities()

    assert response.status_code == 200
    assert response.json() == {"entities": []}


async def test_get_lists_rules_newest_first(authenticated_user, db_session, entity_ids):
    await upsert_entity_preference(
        authenticated_user.id, entity_ids["NATO"], EntityRule.FOLLOW, db_session
    )
    await upsert_entity_preference(
        authenticated_user.id, entity_ids["Brexit"], EntityRule.MUTE, db_session
    )

    response = await get_entities()

    assert response.status_code == 200
    body = response.json()["entities"]
    assert [(item["entity"], item["rule"]) for item in body] == [
        ({"id": entity_ids["Brexit"], "name": "Brexit"}, "mute"),
        ({"id": entity_ids["NATO"], "name": "NATO"}, "follow"),
    ]
    first, second = (datetime.fromisoformat(item["updated_at"]) for item in body)
    assert first > second


# --- PUT ------------------------------------------------------------------


async def test_put_sets_a_rule_and_returns_it(
    authenticated_user, db_session, entity_ids
):
    response = await put_entity(entity_ids["NATO"], {"rule": "follow"})

    assert response.status_code == 200
    body = response.json()
    assert body["entity"] == {"id": entity_ids["NATO"], "name": "NATO"}
    assert body["rule"] == "follow"
    datetime.fromisoformat(body["updated_at"])
    [stored] = await select_entity_preferences(authenticated_user.id, db_session)
    assert (stored.entity_id, stored.rule) == (entity_ids["NATO"], EntityRule.FOLLOW)


async def test_put_changes_an_existing_rule(authenticated_user, db_session, entity_ids):
    await put_entity(entity_ids["NATO"], {"rule": "follow"})

    response = await put_entity(entity_ids["NATO"], {"rule": "less"})

    assert response.status_code == 200
    assert response.json()["rule"] == "less"
    [stored] = await select_entity_preferences(authenticated_user.id, db_session)
    assert stored.rule == EntityRule.LESS


async def test_put_with_an_unknown_entity_returns_404(authenticated_user, db_session):
    response = await put_entity("no-such-entity", {"rule": "follow"})

    assert response.status_code == 404
    assert await select_entity_preferences(authenticated_user.id, db_session) == []


async def test_put_with_an_unknown_rule_returns_422(authenticated_user, entity_ids):
    response = await put_entity(entity_ids["NATO"], {"rule": "love"})

    assert response.status_code == 422


async def test_put_without_a_rule_returns_422(authenticated_user, entity_ids):
    response = await put_entity(entity_ids["NATO"], {})

    assert response.status_code == 422


async def test_put_mute_immediately_refreshes_the_feed(authenticated_user, db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Endpoint Politics")
    muted_story = await world.entry(tag)
    other_story = await world.entry(tag)
    entity_id = await world.link_entity(muted_story, "Muted Person")
    await insert_missing_story_updates(db_session)

    response = await put_entity(entity_id, {"rule": "mute"})

    assert response.status_code == 200
    result = await db_session.execute(
        select(UserFeedItem.story_update_id).where(
            UserFeedItem.user_id == authenticated_user.id
        )
    )
    assert [row[0] for row in result.all()] == [other_story]


# --- DELETE ---------------------------------------------------------------


async def test_delete_removes_the_rule(authenticated_user, db_session, entity_ids):
    await upsert_entity_preference(
        authenticated_user.id, entity_ids["NATO"], EntityRule.MUTE, db_session
    )
    await upsert_entity_preference(
        authenticated_user.id, entity_ids["Brexit"], EntityRule.LESS, db_session
    )

    response = await delete_entity(entity_ids["NATO"])

    assert response.status_code == 204
    assert response.content == b""
    remaining = await select_entity_preferences(authenticated_user.id, db_session)
    assert [p.entity_id for p in remaining] == [entity_ids["Brexit"]]


async def test_delete_without_a_rule_returns_204(authenticated_user, entity_ids):
    response = await delete_entity(entity_ids["NATO"])

    assert response.status_code == 204


async def test_delete_with_an_unknown_entity_returns_404(authenticated_user):
    response = await delete_entity("no-such-entity")

    assert response.status_code == 404
