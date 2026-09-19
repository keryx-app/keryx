"""Unit tests for `add_bookmark` / `remove_bookmark`
(api/services/bookmarks.py).

These functions own the one rule the crud layer doesn't: 404 an unknown
news entry. Unlike votes (api/services/votes.py), there is no
"already-bookmarked" rejection -- a repeat POST just confirms the same end
state, since a bookmark has no value to conflict over. The crud layer is
mocked here; its real DB behaviour is covered by
`tests/integration/api/crud/test_bookmarks.py`. `list_bookmarked_news_for_user`
has no dedicated unit test here for the same reason `list_news_for_user`
(api/services/news.py) doesn't: it's pure orchestration over the crud
layer, exercised end to end by the `GET /news/bookmarks` integration test
instead.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from api.crud.bookmarks import BookmarkItem
from api.services.bookmarks import NewsEntryNotFoundError, add_bookmark, remove_bookmark

ENTRY_ID = "entry-1"
USER_ID = "user-1"


def _patches(*, exists=True, insert_return=None):
    return (
        patch(
            "api.services.bookmarks.news_entry_exists", AsyncMock(return_value=exists)
        ),
        patch(
            "api.services.bookmarks.insert_bookmark",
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
            "api.services.bookmarks.news_entry_exists", AsyncMock(return_value=False)
        ),
        patch("api.services.bookmarks.delete_bookmark", AsyncMock()) as delete_mock,
        pytest.raises(NewsEntryNotFoundError),
    ):
        await remove_bookmark(USER_ID, ENTRY_ID, "db")
    delete_mock.assert_not_awaited()


async def test_remove_bookmark_deletes_when_entry_exists():
    with (
        patch("api.services.bookmarks.news_entry_exists", AsyncMock(return_value=True)),
        patch("api.services.bookmarks.delete_bookmark", AsyncMock()) as delete_mock,
    ):
        await remove_bookmark(USER_ID, ENTRY_ID, "db")
    delete_mock.assert_awaited_once_with(USER_ID, ENTRY_ID, "db")
