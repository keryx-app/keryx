"""Integration tests for the shared `/admin` auth dependency
(`verify_admin_access` in api/dependencies.py).

Exercised through `/admin/news-sources` (GET) since that endpoint already
exists and needs no request body -- every other `/admin/*` route shares the
same router-level dependency (see api/routers/admin/api.py), so this is
sufficient to cover the auth behavior for the whole subtree.
"""

import httpx
from httpx import ASGITransport, AsyncClient

from api.main import app

ADMIN_API_KEY = "test-admin-api-key"
URL = "/admin/news-sources"


async def get_news_sources(headers: dict[str, str] | None = None) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(URL, headers=headers)


async def test_returns_401_when_no_api_key_and_no_cookie_session(db_session):
    response = await get_news_sources()

    assert response.status_code == 401


async def test_returns_200_with_valid_api_key_and_no_cookie_session(db_session):
    response = await get_news_sources(headers={"X-API-Key": ADMIN_API_KEY})

    assert response.status_code == 200


async def test_returns_200_with_superuser_cookie_session_and_no_api_key(
    db_session, authenticated_superuser
):
    response = await get_news_sources()

    assert response.status_code == 200


async def test_returns_403_with_non_superuser_cookie_session_and_no_api_key(
    db_session, authenticated_non_superuser
):
    response = await get_news_sources()

    assert response.status_code == 403


async def test_returns_200_with_invalid_api_key_but_valid_superuser_cookie_session(
    db_session, authenticated_superuser
):
    response = await get_news_sources(headers={"X-API-Key": "wrong-key"})

    assert response.status_code == 200
