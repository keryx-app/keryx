"""Integration tests for `GET /admin/news-entries`.

Uses a real ASGI app instance and a real Postgres instance (see
tests/integration/conftest.py) -- no mocking -- since the behavior under
test is the request/response wiring and the tag/publisher/uncategorized
filtering that spans the router, service, and crud layers.
"""

import httpx
from httpx import ASGITransport, AsyncClient

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
    set_news_entries_classification_status,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from api.main import app
from infrastructure.models.news import ClassificationStatus, FeedType

ADMIN_API_KEY = "test-admin-api-key"
URL = "/admin/news-entries"


async def get_news_entries(params: dict | None = None) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(
            URL, params=params, headers={"X-API-Key": ADMIN_API_KEY}
        )


async def test_returns_401_when_api_key_missing(db_session):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(URL)

    assert response.status_code == 401


async def test_returns_all_entries_when_unfiltered(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-a",
            )
        ],
        source.id,
        db_session,
    )

    response = await get_news_entries()

    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 1
    assert body["pagination"]["total"] == 1
    assert body["items"][0]["classification_status"] == "pending"


async def test_filters_by_tag_id(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)
    ai = await insert_tag("AI", category.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="Football news",
                link="https://example.com/football",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-football",
            ),
            NewsItem(
                title="AI news",
                link="https://example.com/ai",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-ai",
            ),
        ],
        source.id,
        db_session,
    )
    football_id, ai_id = await select_news_entry_ids_by_external_ids(
        ["ext-football", "ext-ai"], db_session
    )
    await set_news_entry_tag(football_id, football.id, db_session)
    await set_news_entry_tag(ai_id, ai.id, db_session)

    response = await get_news_entries(params={"tag_id": football.id})

    assert response.status_code == 200
    body = response.json()
    assert [item["id"] for item in body["items"]] == [football_id]


async def test_filters_by_feed_id(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    reuters = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    ap = await insert_news_feed(
        "AP", "https://example.com/ap.xml", FeedType.RSS, news_source.id, db_session
    )
    await insert_news_entries(
        [
            NewsItem(
                title="Reuters story",
                link="https://example.com/reuters-story",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-reuters",
            )
        ],
        reuters.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="AP story",
                link="https://example.com/ap-story",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-ap",
            )
        ],
        ap.id,
        db_session,
    )

    response = await get_news_entries(params={"feed_id": reuters.id})

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == ["ext-reuters"]


async def test_filters_uncategorized_only(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="Pending story",
                link="https://example.com/pending",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-pending",
            ),
            NewsItem(
                title="Uncategorized story",
                link="https://example.com/uncategorized",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-uncategorized",
            ),
        ],
        source.id,
        db_session,
    )
    _, uncategorized_id = await select_news_entry_ids_by_external_ids(
        ["ext-pending", "ext-uncategorized"], db_session
    )
    await set_news_entries_classification_status(
        [uncategorized_id], ClassificationStatus.UNCATEGORIZED, "test-model", db_session
    )

    response = await get_news_entries(params={"uncategorized": "true"})

    assert response.status_code == 200
    body = response.json()
    assert [item["id"] for item in body["items"]] == [uncategorized_id]
    assert body["items"][0]["classification_status"] == "uncategorized"


async def test_returns_422_when_tag_id_combined_with_uncategorized(db_session):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)

    response = await get_news_entries(
        params={"tag_id": football.id, "uncategorized": "true"}
    )

    assert response.status_code == 422


async def test_reports_is_paywalled_from_the_entrys_source(db_session):
    paywalled_source = await insert_news_source("Paywalled Source", True, db_session)
    paywalled_feed = await insert_news_feed(
        "Paywalled Feed",
        "https://example.com/paywalled.xml",
        FeedType.RSS,
        paywalled_source.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="Behind the paywall",
                link="https://example.com/paywalled-article",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-paywalled",
            )
        ],
        paywalled_feed.id,
        db_session,
    )

    response = await get_news_entries()

    assert response.status_code == 200
    [item] = response.json()["items"]
    assert item["is_paywalled"] is True
