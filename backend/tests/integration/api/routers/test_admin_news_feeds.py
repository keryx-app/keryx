"""Integration tests for the `/admin/news-feeds` endpoints

These use a real ASGI app instance and a real Postgres instance (see
tests/integration/conftest.py) -- no mocking -- since the behavior under test
is the request/response wiring and the persistence it triggers.
"""

from datetime import UTC, datetime, timedelta

import httpx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.feeds import insert_news_source
from api.domains.news.types import NewsItem
from api.main import app
from infrastructure.models.news import FeedType, NewsEntryModel, NewsFeed

ADMIN_API_KEY = "test-admin-api-key"


async def make_news_source(db_session, name: str = "Test Source") -> str:
    source = await insert_news_source(name, False, db_session)
    return source.id


async def get_admin_news_feeds(
    headers: dict[str, str] | None = None,
    params: dict | None = None,
) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(
            "/admin/news-feeds",
            params=params,
            headers={"X-API-Key": ADMIN_API_KEY} if headers is None else headers,
        )


async def post_admin_news_feed(
    payload: dict, headers: dict[str, str] | None = None
) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            "/admin/news-feeds",
            json=payload,
            headers={"X-API-Key": ADMIN_API_KEY} if headers is None else headers,
        )


async def fetch_all(db_session) -> list[NewsFeed]:
    result = await db_session.execute(select(NewsFeed))
    return list(result.scalars().all())


async def test_create_news_feed_persists_row_and_returns_201(db_session):
    payload = {
        "name": "Reuters",
        "feed_url": "https://example.com/reuters.xml",
        "feed_type": "rss",
        "news_source_id": await make_news_source(db_session),
    }

    response = await post_admin_news_feed(payload)

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Reuters"
    assert body["feed_url"] == "https://example.com/reuters.xml"
    assert body["feed_type"] == "rss"
    assert body["id"]

    rows = await fetch_all(db_session)
    assert len(rows) == 1
    assert rows[0].id == body["id"]
    assert rows[0].name == "Reuters"
    assert rows[0].feed_url == "https://example.com/reuters.xml"
    assert rows[0].feed_type == FeedType.RSS


async def test_create_news_feed_with_invalid_feed_type_returns_422(db_session):
    payload = {
        "name": "Reuters",
        "feed_url": "https://example.com/reuters.xml",
        "feed_type": "atom",
        "news_source_id": await make_news_source(db_session),
    }

    response = await post_admin_news_feed(payload)

    assert response.status_code == 422
    assert await fetch_all(db_session) == []


async def test_create_news_feed_returns_401_when_api_key_missing(db_session):
    payload = {
        "name": "Reuters",
        "feed_url": "https://example.com/reuters.xml",
        "feed_type": "rss",
        "news_source_id": await make_news_source(db_session),
    }

    response = await post_admin_news_feed(payload, headers={})

    assert response.status_code == 401
    assert await fetch_all(db_session) == []


async def test_create_news_feed_returns_401_when_api_key_wrong(db_session):
    payload = {
        "name": "Reuters",
        "feed_url": "https://example.com/reuters.xml",
        "feed_type": "rss",
        "news_source_id": await make_news_source(db_session),
    }

    response = await post_admin_news_feed(payload, headers={"X-API-Key": "wrong-key"})

    assert response.status_code == 401
    assert await fetch_all(db_session) == []


async def test_get_news_feeds_returns_empty_list_when_none_exist(db_session):
    response = await get_admin_news_feeds()

    assert response.status_code == 200
    assert response.json() == {"news_feeds": []}


async def test_get_news_feeds_returns_all_created_sources(db_session):
    news_source_id = await make_news_source(db_session)
    created_responses = [
        await post_admin_news_feed(
            {
                "name": "Reuters",
                "feed_url": "https://example.com/reuters.xml",
                "feed_type": "rss",
                "news_source_id": news_source_id,
            }
        ),
        await post_admin_news_feed(
            {
                "name": "AP",
                "feed_url": "https://example.com/ap.xml",
                "feed_type": "rss",
                "news_source_id": news_source_id,
            }
        ),
    ]
    created_ids = {response.json()["id"] for response in created_responses}

    response = await get_admin_news_feeds()

    assert response.status_code == 200
    body = response.json()
    assert {source["id"] for source in body["news_feeds"]} == created_ids
    names_by_id = {source["id"]: source["name"] for source in body["news_feeds"]}
    for created in created_responses:
        created_body = created.json()
        assert names_by_id[created_body["id"]] == created_body["name"]


async def test_get_news_feeds_returns_401_when_api_key_missing(db_session):
    response = await get_admin_news_feeds(headers={})

    assert response.status_code == 401


async def test_get_news_feeds_returns_401_when_api_key_wrong(db_session):
    response = await get_admin_news_feeds(headers={"X-API-Key": "wrong-key"})

    assert response.status_code == 401


async def test_get_news_feeds_includes_stats_with_zero_counts_for_new_source(
    db_session,
):
    created = await post_admin_news_feed(
        {
            "name": "Reuters",
            "feed_url": "https://example.com/reuters.xml",
            "feed_type": "rss",
            "news_source_id": await make_news_source(db_session),
        }
    )
    created_id = created.json()["id"]

    response = await get_admin_news_feeds()

    assert response.status_code == 200
    [source] = response.json()["news_feeds"]
    assert source["id"] == created_id
    assert source["stats"] == {"total_ingested": 0, "ingested_last_24h": 0}


async def test_get_news_feeds_stats_reflect_ingested_entries(db_session):
    created = await post_admin_news_feed(
        {
            "name": "Reuters",
            "feed_url": "https://example.com/reuters.xml",
            "feed_type": "rss",
            "news_source_id": await make_news_source(db_session),
        }
    )
    created_id = created.json()["id"]
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-a",
            )
        ],
        created_id,
        db_session,
    )

    response = await get_admin_news_feeds()

    [source] = response.json()["news_feeds"]
    assert source["stats"]["total_ingested"] == 1
    assert source["stats"]["ingested_last_24h"] == 1


async def test_get_news_feeds_sorts_by_total_ingested_descending(db_session):
    news_source_id = await make_news_source(db_session)
    high = await post_admin_news_feed(
        {
            "name": "Reuters",
            "feed_url": "https://example.com/reuters.xml",
            "feed_type": "rss",
            "news_source_id": news_source_id,
        }
    )
    low = await post_admin_news_feed(
        {
            "name": "AP",
            "feed_url": "https://example.com/ap.xml",
            "feed_type": "rss",
            "news_source_id": news_source_id,
        }
    )
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-a",
            ),
            NewsItem(
                title="B",
                link="https://example.com/b",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-b",
            ),
        ],
        high.json()["id"],
        db_session,
    )

    response = await get_admin_news_feeds(
        params={"sort_by": "total_ingested", "sort_dir": "desc"}
    )

    assert response.status_code == 200
    ids = [source["id"] for source in response.json()["news_feeds"]]
    assert ids == [high.json()["id"], low.json()["id"]]


async def test_get_news_feeds_sorts_by_total_ingested_ascending(db_session):
    news_source_id = await make_news_source(db_session)
    high = await post_admin_news_feed(
        {
            "name": "Reuters",
            "feed_url": "https://example.com/reuters.xml",
            "feed_type": "rss",
            "news_source_id": news_source_id,
        }
    )
    low = await post_admin_news_feed(
        {
            "name": "AP",
            "feed_url": "https://example.com/ap.xml",
            "feed_type": "rss",
            "news_source_id": news_source_id,
        }
    )
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-a",
            ),
            NewsItem(
                title="B",
                link="https://example.com/b",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-b",
            ),
        ],
        high.json()["id"],
        db_session,
    )

    response = await get_admin_news_feeds(
        params={"sort_by": "total_ingested", "sort_dir": "asc"}
    )

    assert response.status_code == 200
    ids = [source["id"] for source in response.json()["news_feeds"]]
    assert ids == [low.json()["id"], high.json()["id"]]


async def test_get_news_feeds_sorts_by_ingested_last_24h_ascending(db_session):
    news_source_id = await make_news_source(db_session)
    stale = await post_admin_news_feed(
        {
            "name": "Reuters",
            "feed_url": "https://example.com/reuters.xml",
            "feed_type": "rss",
            "news_source_id": news_source_id,
        }
    )
    fresh = await post_admin_news_feed(
        {
            "name": "AP",
            "feed_url": "https://example.com/ap.xml",
            "feed_type": "rss",
            "news_source_id": news_source_id,
        }
    )
    await insert_news_entries(
        [
            NewsItem(
                title="Old",
                link="https://example.com/old",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-old",
            )
        ],
        stale.json()["id"],
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="New",
                link="https://example.com/new",
                pub_date="2024-01-01T10:00:00Z",
                external_id="ext-new",
            )
        ],
        fresh.json()["id"],
        db_session,
    )
    old_entry_id = (
        await select_news_entry_ids_by_external_ids(["ext-old"], db_session)
    )[0]
    await db_session.execute(
        update(NewsEntryModel)
        .where(NewsEntryModel.id == old_entry_id)
        .values(ingested_at=datetime.now(UTC) - timedelta(days=2))
    )
    await db_session.commit()

    response = await get_admin_news_feeds(
        params={"sort_by": "ingested_last_24h", "sort_dir": "asc"}
    )

    assert response.status_code == 200
    ids = [source["id"] for source in response.json()["news_feeds"]]
    assert ids == [stale.json()["id"], fresh.json()["id"]]


async def test_get_news_feeds_returns_422_for_invalid_sort_by(db_session):
    response = await get_admin_news_feeds(params={"sort_by": "bogus"})

    assert response.status_code == 422


async def test_get_news_feeds_returns_422_for_invalid_sort_dir(db_session):
    response = await get_admin_news_feeds(
        params={"sort_by": "total_ingested", "sort_dir": "bogus"}
    )

    assert response.status_code == 422
