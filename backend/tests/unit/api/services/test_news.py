"""Unit tests for `refresh_feed_cache_for_user` (api/services/news.py).

The crud layer is mocked here; the real ranking/storage behavior is
covered by the integration tests for `select_all_news_feed_item_ids`
(tests/integration/api/crud/test_news.py) and `replace_user_feed_cache`
(tests/integration/api/crud/test_user_feed.py).
"""

import uuid
from unittest.mock import AsyncMock, Mock, patch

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


async def test_request_feed_cache_refresh_sends_the_invalidation_event():
    from api.services.news import request_feed_cache_refresh

    client = Mock()
    client.send = AsyncMock()
    user_id = uuid.uuid4()
    with patch("api.services.news.get_inngest_client", return_value=client):
        await request_feed_cache_refresh(user_id)

    [event] = client.send.await_args.args
    assert event.name == "news/user-feed.invalidated"
    assert event.data == {"user_id": str(user_id)}


async def test_request_feed_cache_refresh_swallows_send_failures():
    from api.services.news import request_feed_cache_refresh

    client = Mock()
    client.send = AsyncMock(side_effect=RuntimeError("inngest down"))
    with patch("api.services.news.get_inngest_client", return_value=client):
        await request_feed_cache_refresh(uuid.uuid4())


async def test_request_login_refresh_sends_the_login_event():
    from api.services.news import request_login_refresh

    client = Mock()
    client.send = AsyncMock()
    user_id = uuid.uuid4()
    with patch("api.services.news.get_inngest_client", return_value=client):
        await request_login_refresh(user_id)

    [event] = client.send.await_args.args
    assert event.name == "news/user.logged-in"
    assert event.data == {"user_id": str(user_id)}


async def test_request_login_refresh_swallows_send_failures():
    from api.services.news import request_login_refresh

    client = Mock()
    client.send = AsyncMock(side_effect=RuntimeError("inngest down"))
    with patch("api.services.news.get_inngest_client", return_value=client):
        await request_login_refresh(uuid.uuid4())
