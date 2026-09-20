"""Unit tests for `refresh_feed_cache_for_user` (api/services/news.py).

The crud layer is mocked here; the real ranking/storage behavior is
covered by the integration tests for `select_all_news_feed_item_ids`
(tests/integration/api/crud/test_news.py) and `replace_user_feed_cache`
(tests/integration/api/crud/test_user_feed.py).
"""

from unittest.mock import AsyncMock, patch

from api.services.news import refresh_feed_cache_for_user

USER_ID = "user-1"


async def test_refresh_feed_cache_for_user_replaces_cache_with_ranked_ids():
    with (
        patch(
            "api.services.news.select_muted_tag_ids",
            AsyncMock(return_value=["muted-tag-1"]),
        ) as muted_mock,
        patch(
            "api.services.news.select_all_news_feed_item_ids",
            AsyncMock(return_value=["item-2", "item-1"]),
        ) as ranked_mock,
        patch("api.services.news.replace_user_feed_cache", AsyncMock()) as replace_mock,
    ):
        await refresh_feed_cache_for_user(USER_ID, "db")

    muted_mock.assert_awaited_once_with(USER_ID, "db")
    ranked_mock.assert_awaited_once_with(["muted-tag-1"], USER_ID, "db")
    replace_mock.assert_awaited_once_with(USER_ID, ["item-2", "item-1"], "db")
