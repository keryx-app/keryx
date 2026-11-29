"""Unit tests for `attach_entities_to_entries`
(api/domains/news/service/entries.py), with the crud mocked.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from api.domains.news.service.entries import attach_entities_to_entries
from api.domains.news.types import EntryEntityItem, NewsEntryItem, NewsFeedItem
from infrastructure.models.news import FeedType
from infrastructure.models.user import EntityRule

USER_ID = "user-1"
NATO = EntryEntityItem(id="entity-nato", name="NATO", rule=EntityRule.FOLLOW)


def _entry(entry_id: str) -> NewsEntryItem:
    return NewsEntryItem(
        id=entry_id,
        title=f"Title {entry_id}",
        url=f"https://example.com/{entry_id}",
        date=datetime(2024, 1, 1, tzinfo=UTC),
        external_id=None,
        news_feed=NewsFeedItem(
            id="feed-1",
            name="Feed",
            feed_url="https://example.com/feed.xml",
            feed_type=FeedType.RSS,
        ),
    )


async def test_attach_entities_to_entries_sets_each_entrys_entities_in_one_call():
    first, second = _entry("entry-1"), _entry("entry-2")
    with patch(
        "api.domains.news.service.entries.select_entities_with_rules_for_entries",
        AsyncMock(return_value={"entry-1": [NATO]}),
    ) as select_mock:
        await attach_entities_to_entries([first, second], USER_ID, "db")

    select_mock.assert_awaited_once_with(["entry-1", "entry-2"], USER_ID, "db")
    assert first.entities_with_rules == [NATO]
    assert second.entities_with_rules == []


async def test_attach_entities_to_entries_skips_the_query_for_no_entries():
    with patch(
        "api.domains.news.service.entries.select_entities_with_rules_for_entries",
        AsyncMock(return_value={}),
    ) as select_mock:
        await attach_entities_to_entries([], USER_ID, "db")

    select_mock.assert_not_awaited()
