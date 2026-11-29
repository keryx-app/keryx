"""Integration tests for `insert_news_source` and `select_news_source_by_name`
(api/domains/ranking/crud/feed.py).

Run against a real Postgres instance (see tests/integration/conftest.py) so
the round trip through the real `news_sources` table is exercised for real.
"""

from api.domains.news.crud.feeds import (
    insert_news_source,
    select_news_source_by_name,
    update_news_source_is_paywalled,
)
from api.domains.news.types import NewsSourceItem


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


async def test_update_news_source_is_paywalled_persists_the_new_value(db_session):
    created = await insert_news_source("TechCrunch", False, db_session)

    updated = await update_news_source_is_paywalled(created.id, True, db_session)

    assert updated == NewsSourceItem(
        id=created.id, name="TechCrunch", is_paywalled=True
    )
    found = await select_news_source_by_name("TechCrunch", db_session)
    assert found.is_paywalled is True
