"""Unit tests for reading feeds (api/domains/news/service/ingestion.py). The
feed reader and the crud are mocked."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from api.domains.news.service.ingestion import refresh_news_entry_summaries
from api.platform.readers.rss_reader import RssNewsItem

_DB = "db-session"
_MODULE = "api.domains.news.service.ingestion"


def _item(link: str, summary: str | None) -> RssNewsItem:
    return RssNewsItem(
        title="A headline",
        link=link,
        pub_date=datetime(2026, 12, 5, tzinfo=UTC),
        external_id=link,
        summary=summary,
    )


class _FakeReader:
    """Stands in for `RssNewsReader`, serving fixed items per feed url."""

    items_by_url: dict[str, list[RssNewsItem]] = {}

    def __init__(self, url: str):
        self.url = url

    async def read(self):
        for item in self.items_by_url.get(self.url, []):
            yield item


async def test_refresh_news_entry_summaries_fills_summaries_from_every_feed():
    feeds = [
        SimpleNamespace(name="A", feed_url="a"),
        SimpleNamespace(name="B", feed_url="b"),
    ]
    _FakeReader.items_by_url = {
        "a": [_item("https://x/1", "One."), _item("https://x/2", None)],
        "b": [_item("https://x/3", "Three.")],
    }
    update = AsyncMock(return_value=2)
    with (
        patch(f"{_MODULE}.select_news_feeds", AsyncMock(return_value=feeds)),
        patch(f"{_MODULE}.RssNewsReader", _FakeReader),
        patch(f"{_MODULE}.update_missing_news_entry_summaries", update),
    ):
        updated = await refresh_news_entry_summaries(_DB)

    assert updated == 2
    update.assert_awaited_once_with(
        {"https://x/1": "One.", "https://x/3": "Three."}, _DB
    )
