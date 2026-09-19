"""Integration tests for `POST` / `DELETE /news/bookmarks/{news_entry_id}`
and `GET /news/bookmarks` (routers/news).

Real ASGI app + real Postgres (see tests/integration/api/conftest.py for the
`authenticated_user` and `superuser` fixtures). Covers auth, the idempotent
add/remove paths, the unknown-entry 404, and (once Task 5 lands) the
listing schema -- behaviour that spans router, service, crud, and the
`bookmarks` unique constraint.
"""

from datetime import UTC, datetime

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from api.crud.bookmarks import insert_bookmark, select_bookmark
from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_source,
    select_news_entry_ids_by_external_ids,
)
from api.main import app
from infrastructure.models.news import FeedType


async def post_bookmark(entry_id: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(f"/news/{entry_id}/bookmarks")


async def delete_bookmark_via_api(entry_id: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.delete(f"/news/{entry_id}/bookmarks")


@pytest.fixture
async def entry_id(db_session) -> str:
    source = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )
    item = NewsItem(
        title="A News Title",
        link="https://example.com/a",
        pub_date=datetime(2024, 1, 1, tzinfo=UTC),
        external_id="ext-1",
    )
    await insert_news_entries([item], source.id, db_session)
    [created_id] = await select_news_entry_ids_by_external_ids(["ext-1"], db_session)
    return created_id


async def test_returns_401_when_unauthenticated(entry_id):
    response = await post_bookmark(entry_id)
    assert response.status_code == 401


async def test_creates_a_bookmark(authenticated_user, entry_id):
    response = await post_bookmark(entry_id)

    assert response.status_code == 201
    assert response.json() == {"news_entry_id": entry_id}


async def test_creating_the_same_bookmark_twice_is_idempotent(
    authenticated_user, entry_id
):
    await post_bookmark(entry_id)

    response = await post_bookmark(entry_id)

    assert response.status_code == 201
    assert response.json() == {"news_entry_id": entry_id}


async def test_create_returns_404_for_unknown_news_entry(authenticated_user):
    response = await post_bookmark("00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404


async def test_delete_removes_an_existing_bookmark(authenticated_user, entry_id):
    await post_bookmark(entry_id)

    response = await delete_bookmark_via_api(entry_id)

    assert response.status_code == 204


async def test_delete_is_idempotent_when_no_bookmark_exists(
    authenticated_user, entry_id
):
    response = await delete_bookmark_via_api(entry_id)

    assert response.status_code == 204


async def test_delete_returns_401_when_unauthenticated(entry_id):
    response = await delete_bookmark_via_api(entry_id)

    assert response.status_code == 401


async def test_delete_returns_404_for_unknown_news_entry(authenticated_user):
    response = await delete_bookmark_via_api("00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404


async def test_delete_only_removes_the_callers_own_bookmark(
    db_session, authenticated_user, superuser, entry_id
):
    await insert_bookmark(superuser.id, entry_id, db_session)
    await post_bookmark(entry_id)

    await delete_bookmark_via_api(entry_id)

    assert await select_bookmark(superuser.id, entry_id, db_session) is not None
