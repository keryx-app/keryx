"""Integration tests for GET/PUT /users/me/feed-settings (routers/users_me).
Real ASGI app + real Postgres (see tests/integration/api/conftest.py for
`authenticated_user`)."""

import httpx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from api.main import app
from infrastructure.models.user import User

FEED_SETTINGS_URL = "/users/me/feed-settings"


async def get_feed_settings() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(FEED_SETTINGS_URL)


async def put_feed_settings(payload: dict) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.put(FEED_SETTINGS_URL, json=payload)


async def test_get_returns_401_when_unauthenticated():
    response = await get_feed_settings()

    assert response.status_code == 401


async def test_put_returns_401_when_unauthenticated():
    response = await put_feed_settings({"hide_paywalled": True})

    assert response.status_code == 401


async def test_get_defaults_hide_paywalled_to_false(authenticated_user):
    response = await get_feed_settings()

    assert response.status_code == 200
    assert response.json() == {"hide_paywalled": False}


async def test_put_saves_hide_paywalled_and_returns_it(authenticated_user, db_session):
    response = await put_feed_settings({"hide_paywalled": True})

    assert response.status_code == 200
    assert response.json() == {"hide_paywalled": True}
    stored = await db_session.scalar(
        select(User.hide_paywalled).where(User.id == authenticated_user.id)
    )
    assert stored is True


async def test_put_then_get_reads_the_saved_value(authenticated_user):
    await put_feed_settings({"hide_paywalled": True})
    await put_feed_settings({"hide_paywalled": False})

    response = await get_feed_settings()

    assert response.json() == {"hide_paywalled": False}


async def test_put_rejects_a_missing_field(authenticated_user):
    response = await put_feed_settings({})

    assert response.status_code == 422
