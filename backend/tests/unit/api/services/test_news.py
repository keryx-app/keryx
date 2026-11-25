"""Unit tests for `refresh_feed_cache_for_user` (api/services/news.py).

The crud layer is mocked here; the real ranking/storage behavior is
covered by the integration tests for `select_all_news_feed_item_ids`
(tests/integration/api/crud/test_news.py) and `replace_user_feed_cache`
(tests/integration/api/crud/test_user_feed.py).
"""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock, patch

from api.crud.entities import EntryEntityItem
from api.crud.news import NewsEntryItem, NewsFeedItem
from api.crud.news_groups import NewsGroupItem
from api.services.news import (
    attach_entities_to_entries,
    list_news_for_user,
    refresh_feed_cache_for_user,
)
from infrastructure.models.news import FeedType
from infrastructure.models.user import EntityRule

USER_ID = "user-1"


async def test_refresh_feed_cache_for_user_replaces_cache_with_ranked_ids():
    with (
        patch(
            "api.services.news.select_muted_tag_ids",
            AsyncMock(return_value=["muted-tag-1"]),
        ) as muted_mock,
        patch(
            "api.services.news.select_muted_entity_ids",
            AsyncMock(return_value=["muted-entity-1"]),
        ) as muted_entities_mock,
        patch(
            "api.services.news.select_all_news_feed_item_ids",
            AsyncMock(return_value=["item-2", "item-1"]),
        ) as ranked_mock,
        patch("api.services.news.replace_user_feed_cache", AsyncMock()) as replace_mock,
    ):
        await refresh_feed_cache_for_user(USER_ID, "db")

    muted_mock.assert_awaited_once_with(USER_ID, "db")
    muted_entities_mock.assert_awaited_once_with(USER_ID, "db")
    ranked_mock.assert_awaited_once_with(
        ["muted-tag-1"], USER_ID, "db", muted_entity_ids=["muted-entity-1"]
    )
    replace_mock.assert_awaited_once_with(USER_ID, ["item-2", "item-1"], "db")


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


NATO = EntryEntityItem(id="entity-nato", name="NATO", rule=EntityRule.FOLLOW)


async def test_attach_entities_to_entries_sets_each_entrys_entities_in_one_call():
    first, second = _entry("entry-1"), _entry("entry-2")
    with patch(
        "api.services.news.select_entities_with_rules_for_entries",
        AsyncMock(return_value={"entry-1": [NATO]}),
    ) as select_mock:
        await attach_entities_to_entries([first, second], USER_ID, "db")

    select_mock.assert_awaited_once_with(["entry-1", "entry-2"], USER_ID, "db")
    assert first.entities_with_rules == [NATO]
    assert second.entities_with_rules == []


async def test_attach_entities_to_entries_skips_the_query_for_no_entries():
    with patch(
        "api.services.news.select_entities_with_rules_for_entries",
        AsyncMock(return_value={}),
    ) as select_mock:
        await attach_entities_to_entries([], USER_ID, "db")

    select_mock.assert_not_awaited()


async def test_list_news_for_user_loads_entities_once_for_the_whole_page():
    standalone = _entry("entry-1")
    grouped = [_entry("entry-2"), _entry("entry-3")]
    # model_construct skips validation, so the group needs no tag here.
    group = NewsGroupItem.model_construct(id="group-1", title="G", entries=grouped)
    with (
        patch("api.services.news.count_user_feed_cache", AsyncMock(return_value=2)),
        patch(
            "api.services.news.select_user_feed_cache_page",
            AsyncMock(return_value=["group-1", "entry-1"]),
        ),
        patch(
            "api.services.news.select_news_groups_by_ids",
            AsyncMock(return_value=[group]),
        ),
        patch(
            "api.services.news.select_news_entries_by_ids",
            AsyncMock(return_value=[standalone]),
        ),
        patch(
            "api.services.news.select_bookmarked_entry_ids_for_entries",
            AsyncMock(return_value=set()),
        ),
        patch(
            "api.services.news.select_entities_with_rules_for_entries",
            AsyncMock(return_value={"entry-1": [NATO], "entry-3": [NATO]}),
        ) as select_mock,
    ):
        items, total = await list_news_for_user(USER_ID, 20, 0, "db")

    select_mock.assert_awaited_once_with(
        ["entry-1", "entry-2", "entry-3"], USER_ID, "db"
    )
    assert total == 2
    assert items == [group, standalone]
    assert standalone.entities_with_rules == [NATO]
    assert [entry.entities_with_rules for entry in group.entries] == [[], [NATO]]
