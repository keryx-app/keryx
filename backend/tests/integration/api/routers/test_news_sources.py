"""Integration tests for the public `/news-sources` endpoint (routers/news_sources).

These use a real ASGI app instance and a real Postgres instance (see
tests/integration/conftest.py) -- no mocking -- since the behavior under test
is the request/response wiring and the persistence it triggers.
"""

import httpx
from httpx import ASGITransport, AsyncClient

from api.crud.news import insert_news_source
from api.main import app
from infrastructure.models.news import FeedType


async def get_news_sources() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/news-sources")


async def test_get_news_sources_returns_empty_list_when_none_exist(db_session):
    response = await get_news_sources()

    assert response.status_code == 200
    assert response.json() == {"news_sources": []}


async def test_get_news_sources_returns_all_created_sources(db_session):
    created = [
        await insert_news_source(
            "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
        ),
        await insert_news_source(
            "AP", "https://example.com/ap.xml", FeedType.RSS, db_session
        ),
    ]
    created_ids = {source.id for source in created}

    response = await get_news_sources()

    assert response.status_code == 200
    body = response.json()
    assert {source["id"] for source in body["news_sources"]} == created_ids
    names_by_id = {source["id"]: source["name"] for source in body["news_sources"]}
    for source in created:
        assert names_by_id[source.id] == source.name


async def test_post_news_source_not_exposed_on_public_router(db_session):
    payload = {
        "name": "Reuters",
        "feed_url": "https://example.com/reuters.xml",
        "feed_type": "rss",
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/news-sources", json=payload)

    assert response.status_code == 405
