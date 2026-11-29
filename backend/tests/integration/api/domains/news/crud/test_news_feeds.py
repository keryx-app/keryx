"""Integration tests for `insert_news_feed` and `select_news_feeds`
(api/domains/ranking/crud/feed.py).

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so the round trip through the real
`news_feeds` table -- including the `feed_type` enum column -- is
exercised for real, rather than assumed via a mock.
"""

from sqlalchemy import select

from api.domains.news.crud.feeds import (
    insert_news_feed,
    insert_news_source,
    select_news_feeds,
)
from api.domains.news.types import NewsFeedItem
from infrastructure.models.news import FeedType, NewsFeed


async def fetch_all(db_session) -> list[NewsFeed]:
    result = await db_session.execute(select(NewsFeed))
    return list(result.scalars().all())


async def test_insert_news_feed_persists_row_and_returns_it(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    created = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )

    assert isinstance(created, NewsFeedItem)
    assert created.name == "Reuters"
    assert created.feed_url == "https://example.com/reuters.xml"
    assert created.feed_type == FeedType.RSS
    assert created.id

    rows = await fetch_all(db_session)
    assert len(rows) == 1
    assert rows[0].id == created.id
    assert rows[0].name == "Reuters"
    assert rows[0].feed_url == "https://example.com/reuters.xml"
    assert rows[0].feed_type == FeedType.RSS


async def test_insert_news_feed_assigns_distinct_ids_to_each_row(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    first = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    second = await insert_news_feed(
        "AP", "https://example.com/ap.xml", FeedType.RSS, news_source.id, db_session
    )

    assert first.id != second.id

    rows = await fetch_all(db_session)
    assert {row.id for row in rows} == {first.id, second.id}


async def test_select_news_feeds_returns_all_inserted_sources(db_session):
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

    sources = await select_news_feeds(db_session)

    assert {source.id for source in sources} == {reuters.id, ap.id}
    sources_by_id = {source.id: source for source in sources}
    assert sources_by_id[reuters.id] == reuters
    assert sources_by_id[ap.id] == ap


async def test_select_news_feeds_with_no_rows_returns_empty_list(db_session):
    sources = await select_news_feeds(db_session)

    assert sources == []
