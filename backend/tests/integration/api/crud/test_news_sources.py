"""Integration tests for `insert_news_source` and `select_news_source_by_name`
(api/crud/news.py).

Run against a real Postgres instance (see tests/integration/conftest.py) so
the round trip through the real `news_sources` table is exercised for real.
"""

from api.crud.news import (
    NewsSourceItem,
    insert_news_source,
    select_news_source_by_name,
)


async def test_insert_news_source_persists_row_and_returns_it(db_session):
    created = await insert_news_source("BBC", False, db_session)

    assert isinstance(created, NewsSourceItem)
    assert created.name == "BBC"
    assert created.is_paywalled is False
    assert created.id


async def test_insert_news_source_can_create_a_paywalled_source(db_session):
    created = await insert_news_source("Financial Times", True, db_session)

    assert created.is_paywalled is True


async def test_select_news_source_by_name_returns_the_matching_row(db_session):
    created = await insert_news_source("BBC", False, db_session)

    found = await select_news_source_by_name("BBC", db_session)

    assert found == created


async def test_select_news_source_by_name_returns_none_when_missing(db_session):
    found = await select_news_source_by_name("Nonexistent", db_session)

    assert found is None
