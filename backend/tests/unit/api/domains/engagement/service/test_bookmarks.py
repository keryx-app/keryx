"""Unit tests for `add_bookmark` / `remove_bookmark`
(api/domains/engagement/service/bookmarks.py).

These functions own the one rule the crud layer doesn't: 404 an unknown
news entry. There is no "already-bookmarked" rejection -- a repeat POST
just confirms the same end state, since a bookmark has no value to conflict
over. The crud layer is mocked here; its real DB behaviour is covered by
`tests/integration/api/domains/engagement/crud/test_bookmarks.py`.
`list_bookmarked_news_for_user`
is exercised end to end by the `GET /news/bookmarks` integration test; its
unit test here only pins that entities load in one call per page.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from api.domains.engagement.service.bookmarks import (
    add_bookmark,
    list_bookmarked_news_for_user,
    remove_bookmark,
)
from api.domains.engagement.service.errors import NewsEntryNotFoundError
from api.domains.engagement.types import BookmarkItem
from api.domains.news.types import EntryEntityItem, NewsEntryItem, NewsFeedItem
from infrastructure.models.news import FeedType
from infrastructure.models.user import EntityRule

ENTRY_ID = "entry-1"
USER_ID = "user-1"


def _patches(*, exists=True, insert_return=None):
    return (
        patch(
            "api.domains.engagement.service.bookmarks.entry_exists",
            AsyncMock(return_value=exists),
        ),
        patch(
            "api.domains.engagement.service.bookmarks.insert_bookmark",
            AsyncMock(
                return_value=insert_return
                or BookmarkItem(
                    news_entry_id=ENTRY_ID, created_at=datetime(2024, 1, 1, tzinfo=UTC)
                )
            ),
        ),
    )


async def test_add_bookmark_raises_not_found_when_entry_missing():
    exists_p, insert_p = _patches(exists=False)
    with exists_p, insert_p as insert_mock, pytest.raises(NewsEntryNotFoundError):
        await add_bookmark(USER_ID, ENTRY_ID, "db")
    insert_mock.assert_not_awaited()


async def test_add_bookmark_inserts_when_entry_exists():
    expected = BookmarkItem(
        news_entry_id=ENTRY_ID, created_at=datetime(2024, 1, 1, tzinfo=UTC)
    )
    exists_p, insert_p = _patches(insert_return=expected)
    with exists_p, insert_p as insert_mock:
        result = await add_bookmark(USER_ID, ENTRY_ID, "db")
    assert result == expected
    insert_mock.assert_awaited_once_with(USER_ID, ENTRY_ID, "db")


async def test_remove_bookmark_raises_not_found_when_entry_missing():
    with (
        patch(
            "api.domains.engagement.service.bookmarks.entry_exists",
            AsyncMock(return_value=False),
        ),
        patch(
            "api.domains.engagement.service.bookmarks.delete_bookmark", AsyncMock()
        ) as delete_mock,
        pytest.raises(NewsEntryNotFoundError),
    ):
        await remove_bookmark(USER_ID, ENTRY_ID, "db")
    delete_mock.assert_not_awaited()


async def test_remove_bookmark_deletes_when_entry_exists():
    with (
        patch(
            "api.domains.engagement.service.bookmarks.entry_exists",
            AsyncMock(return_value=True),
        ),
        patch(
            "api.domains.engagement.service.bookmarks.delete_bookmark", AsyncMock()
        ) as delete_mock,
    ):
        await remove_bookmark(USER_ID, ENTRY_ID, "db")
    delete_mock.assert_awaited_once_with(USER_ID, ENTRY_ID, "db")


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


async def test_list_bookmarked_news_loads_entities_once_for_the_whole_page():
    entries = [_entry("entry-1"), _entry("entry-2")]
    mute = EntryEntityItem(id="entity-1", name="NATO", rule=EntityRule.MUTE)
    with (
        patch(
            "api.domains.engagement.service.bookmarks.count_bookmarks_for_user",
            AsyncMock(return_value=2),
        ),
        patch(
            "api.domains.engagement.service.bookmarks.select_bookmarked_entry_ids",
            AsyncMock(return_value=["entry-2", "entry-1"]),
        ),
        patch(
            "api.domains.engagement.service.bookmarks.get_news_entries",
            AsyncMock(return_value=entries),
        ),
        patch(
            "api.domains.news.service.entries.select_entities_with_rules_for_entries",
            AsyncMock(return_value={"entry-2": [mute]}),
        ) as select_mock,
    ):
        items, total = await list_bookmarked_news_for_user("user-1", 20, 0, "db")

    select_mock.assert_awaited_once_with(["entry-1", "entry-2"], "user-1", "db")
    assert total == 2
    assert [item.id for item in items] == ["entry-2", "entry-1"]
    assert items[0].entities_with_rules == [mute]
    assert items[1].entities_with_rules == []
