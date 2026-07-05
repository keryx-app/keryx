"""Integration tests for `insert_news_source` and `select_news_sources`
(api/crud/news.py).

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so the round trip through the real
`news_sources` table -- including the `feed_type` enum column -- is
exercised for real, rather than assumed via a mock.
"""

from sqlalchemy import select

from api.crud.news import NewsSourceItem, insert_news_source, select_news_sources
from infrastructure.models.news import FeedType, NewsSource


async def fetch_all(db_session) -> list[NewsSource]:
    result = await db_session.execute(select(NewsSource))
    return list(result.scalars().all())


async def test_insert_news_source_persists_row_and_returns_it(db_session):
    created = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )

    assert isinstance(created, NewsSourceItem)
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


async def test_insert_news_source_assigns_distinct_ids_to_each_row(db_session):
    first = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )
    second = await insert_news_source(
        "AP", "https://example.com/ap.xml", FeedType.RSS, db_session
    )

    assert first.id != second.id

    rows = await fetch_all(db_session)
    assert {row.id for row in rows} == {first.id, second.id}


async def test_select_news_sources_returns_all_inserted_sources(db_session):
    reuters = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )
    ap = await insert_news_source(
        "AP", "https://example.com/ap.xml", FeedType.RSS, db_session
    )

    sources = await select_news_sources(db_session)

    assert {source.id for source in sources} == {reuters.id, ap.id}
    sources_by_id = {source.id: source for source in sources}
    assert sources_by_id[reuters.id] == reuters
    assert sources_by_id[ap.id] == ap


async def test_select_news_sources_with_no_rows_returns_empty_list(db_session):
    sources = await select_news_sources(db_session)

    assert sources == []
