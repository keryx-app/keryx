"""Unit tests for api.domains.ranking.service.feed.get_or_create_news_source.

Mocks the crud layer entirely -- no DB -- since this only tests the
get-vs-create branching, not persistence (see
tests/integration/api/domains/news/crud/test_news_sources.py for that).
"""

from unittest.mock import AsyncMock, patch

from api.domains.news.service.feeds import (
    get_or_create_news_source,
    sync_news_source_is_paywalled,
)
from api.domains.news.types import NewsSourceItem


def make_source(name: str = "BBC", is_paywalled: bool = False) -> NewsSourceItem:
    return NewsSourceItem(id="source-1", name=name, is_paywalled=is_paywalled)


async def test_get_or_create_news_source_returns_existing_source_by_name():
    db = object()
    existing = make_source()
    with (
        patch(
            "api.domains.news.service.feeds.select_news_source_by_name",
            AsyncMock(return_value=existing),
        ) as select_mock,
        patch(
            "api.domains.news.service.feeds.insert_news_source", AsyncMock()
        ) as insert_mock,
    ):
        result = await get_or_create_news_source("BBC", False, db=db)

    assert result == existing
    select_mock.assert_awaited_once_with("BBC", db)
    insert_mock.assert_not_awaited()


async def test_get_or_create_news_source_creates_when_missing():
    db = object()
    created = make_source(name="AP")
    with (
        patch(
            "api.domains.news.service.feeds.select_news_source_by_name",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.domains.news.service.feeds.insert_news_source",
            AsyncMock(return_value=created),
        ) as insert_mock,
    ):
        result = await get_or_create_news_source("AP", True, db=db)

    assert result == created
    insert_mock.assert_awaited_once_with("AP", True, db)


async def test_sync_news_source_is_paywalled_leaves_a_matching_source_untouched():
    db = object()
    source = make_source(is_paywalled=True)
    with patch(
        "api.domains.news.service.feeds.update_news_source_is_paywalled", AsyncMock()
    ) as update_mock:
        result = await sync_news_source_is_paywalled(source, True, db)

    assert result == source
    update_mock.assert_not_awaited()


async def test_sync_news_source_is_paywalled_updates_a_mismatched_source():
    db = object()
    source = make_source(is_paywalled=False)
    updated = make_source(is_paywalled=True)
    with patch(
        "api.domains.news.service.feeds.update_news_source_is_paywalled",
        AsyncMock(return_value=updated),
    ) as update_mock:
        result = await sync_news_source_is_paywalled(source, True, db)

    assert result == updated
    update_mock.assert_awaited_once_with(source.id, True, db)
