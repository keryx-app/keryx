"""Unit tests for `refresh_feed_cache_for_user` (api/domains/ranking/service/feed.py).

The crud layer is mocked here; the real ranking/storage behavior is
covered by the integration tests for `build_ranked_feed_query`
(tests/integration/api/domains/ranking/crud/test_feed.py) and `rebuild_user_feed_cache`
(tests/integration/api/domains/ranking/crud/test_user_feed.py).
"""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock, patch

from api.domains.news.types import EntryEntityItem, NewsEntryItem, NewsFeedItem
from api.domains.ranking.service.feed import (
    FEED_CACHE_SIZE,
    feed_breaking_item_ids,
    list_news_for_user,
    refresh_feed_cache_for_user,
)
from api.domains.stories.types import StoryUpdateItem
from api.domains.users.types import FeedSettingsItem
from infrastructure.models.news import FeedType
from infrastructure.models.user import EntityRule

USER_ID = "user-1"


async def test_refresh_feed_cache_for_user_rebuilds_the_capped_cache():
    with (
        patch(
            "api.domains.ranking.service.feed.muted_tag_ids",
            AsyncMock(return_value=["muted-tag-1"]),
        ) as muted_mock,
        patch(
            "api.domains.ranking.service.feed.muted_entity_ids",
            AsyncMock(return_value=["muted-entity-1"]),
        ) as muted_entities_mock,
        patch(
            "api.domains.ranking.service.feed.rebuild_user_feed_cache", AsyncMock()
        ) as rebuild_mock,
    ):
        await refresh_feed_cache_for_user(USER_ID, "db")

    muted_mock.assert_awaited_once_with(USER_ID, "db")
    muted_entities_mock.assert_awaited_once_with(USER_ID, "db")
    rebuild_mock.assert_awaited_once_with(
        USER_ID, ["muted-tag-1"], ["muted-entity-1"], FEED_CACHE_SIZE, "db"
    )


async def test_request_login_refresh_sends_the_login_event():
    from api.domains.ranking.service.feed import request_login_refresh

    client = Mock()
    client.send = AsyncMock()
    user_id = uuid.uuid4()
    with patch(
        "api.domains.ranking.service.feed.get_inngest_client", return_value=client
    ):
        await request_login_refresh(user_id)

    [event] = client.send.await_args.args
    assert event.name == "news/user.logged-in"
    assert event.data == {"user_id": str(user_id)}


async def test_request_login_refresh_swallows_send_failures():
    from api.domains.ranking.service.feed import request_login_refresh

    client = Mock()
    client.send = AsyncMock(side_effect=RuntimeError("inngest down"))
    with patch(
        "api.domains.ranking.service.feed.get_inngest_client", return_value=client
    ):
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


def _update(update_id: str, entries: list[NewsEntryItem]) -> StoryUpdateItem:
    # model_construct skips validation, so the update needs no tag here.
    return StoryUpdateItem.model_construct(id=update_id, headline="G", entries=entries)


def _patch_page(item_ids: list[str], updates: list[StoryUpdateItem]):
    return (
        patch(
            "api.domains.ranking.service.feed.count_user_feed_cache",
            AsyncMock(return_value=len(item_ids)),
        ),
        patch(
            "api.domains.ranking.service.feed.select_user_feed_cache_page",
            AsyncMock(return_value=item_ids),
        ),
        patch(
            "api.domains.ranking.service.feed.select_story_updates_by_ids",
            AsyncMock(return_value=updates),
        ),
        patch(
            "api.domains.ranking.service.feed.bookmarked_entry_ids",
            AsyncMock(return_value=set()),
        ),
        patch(
            "api.domains.news.service.entries.select_entities_with_rules_for_entries",
            AsyncMock(return_value={}),
        ),
    )


async def test_list_news_for_user_loads_entities_once_for_the_whole_page():
    standalone = _entry("entry-1")
    group = _update("update-1", [_entry("entry-2"), _entry("entry-3")])
    single = _update("entry-1", [standalone])
    with (
        patch(
            "api.domains.ranking.service.feed.count_user_feed_cache",
            AsyncMock(return_value=2),
        ),
        patch(
            "api.domains.ranking.service.feed.select_user_feed_cache_page",
            AsyncMock(return_value=["update-1", "entry-1"]),
        ),
        patch(
            "api.domains.ranking.service.feed.select_story_updates_by_ids",
            AsyncMock(return_value=[single, group]),
        ),
        patch(
            "api.domains.ranking.service.feed.bookmarked_entry_ids",
            AsyncMock(return_value=set()),
        ),
        patch(
            "api.domains.news.service.entries.select_entities_with_rules_for_entries",
            AsyncMock(return_value={"entry-1": [NATO], "entry-3": [NATO]}),
        ) as select_mock,
    ):
        items, total = await list_news_for_user(USER_ID, 20, 0, "db")

    select_mock.assert_awaited_once_with(
        ["entry-2", "entry-3", "entry-1"], USER_ID, "db"
    )
    assert total == 2
    assert items == [group, standalone]
    assert standalone.entities_with_rules == [NATO]
    assert [entry.entities_with_rules for entry in group.entries] == [[], [NATO]]


async def test_list_news_for_user_returns_a_single_article_update_as_its_article():
    article = _entry("entry-1")
    patches = _patch_page(["entry-1"], [_update("entry-1", [article])])
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        items, _total = await list_news_for_user(USER_ID, 20, 0, "db")

    assert items == [article]


async def test_list_news_for_user_skips_cached_ids_whose_update_is_gone():
    group = _update("update-1", [_entry("entry-2"), _entry("entry-3")])
    patches = _patch_page(["gone", "update-1"], [group])
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        items, _total = await list_news_for_user(USER_ID, 20, 0, "db")

    assert items == [group]


async def test_list_news_for_user_strips_paywalled_articles_from_a_mixed_update():
    free = _entry("entry-2")
    paywalled = _entry("entry-3").model_copy(update={"is_paywalled": True})
    group = _update("update-1", [free, paywalled])
    patches = _patch_page(["update-1"], [group])
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        items, _total = await list_news_for_user(
            USER_ID, 20, 0, "db", hide_paywalled=True
        )

    assert items == [group]
    assert group.entries == [free]


async def test_feed_story_markers_key_groups_by_update_and_entries_by_article():
    from api.domains.ranking.service.feed import feed_story_markers
    from api.domains.stories.types import StoryOverviewItem, StoryOverviewUpdateItem

    def entry(entry_id):
        return NewsEntryItem.model_construct(id=entry_id)

    group = StoryUpdateItem.model_construct(id="u-group", entries=[])
    lone = entry("e-lone")
    solo = entry("e-solo")
    story = StoryOverviewItem(
        story_id="s",
        title="Cup final",
        updates=[
            StoryOverviewUpdateItem(
                id="u-lone",
                headline="Early",
                first_entry_at=datetime(2026, 1, 1, tzinfo=UTC),
            ),
            StoryOverviewUpdateItem(
                id="u-group",
                headline="Final played",
                first_entry_at=datetime(2026, 1, 2, tzinfo=UTC),
            ),
        ],
    )
    with (
        patch(
            "api.domains.ranking.service.feed.update_ids_of_entries",
            AsyncMock(return_value={"e-lone": "u-lone", "e-solo": "u-solo"}),
        ),
        patch(
            "api.domains.ranking.service.feed.story_overviews",
            AsyncMock(return_value={"u-lone": story, "u-group": story}),
        ) as overviews,
    ):
        markers = await feed_story_markers([group, lone, solo], "db")

    assert set(markers) == {"u-group", "e-lone"}
    assert [u.id for u in markers["u-group"].earlier_updates] == ["u-lone"]
    assert markers["e-lone"].earlier_updates == []
    assert sorted(overviews.await_args.args[0]) == ["u-group", "u-lone", "u-solo"]


async def test_refresh_after_settings_change_rebuilds_the_feed_then_asks_for_text():
    from api.domains.ranking.service.feed import refresh_after_settings_change

    calls = []

    async def refresh(user_id, db):
        calls.append(("feed", user_id))

    async def request(user_ids, db):
        calls.append(("texts", user_ids))

    with (
        patch("api.domains.ranking.service.feed.refresh_feed_cache_for_user", refresh),
        patch("api.domains.ranking.service.feed.request_story_texts", request),
    ):
        await refresh_after_settings_change("user-1", "db")

    assert calls == [("feed", "user-1"), ("texts", ["user-1"])]


async def test_feed_breaking_item_ids_is_empty_for_a_reader_who_opted_out():
    lookup = AsyncMock()
    with (
        patch(
            "api.domains.ranking.service.feed.get_feed_settings",
            AsyncMock(
                return_value=FeedSettingsItem(
                    hide_paywalled=False, include_breaking_news=False
                )
            ),
        ),
        patch("api.domains.ranking.service.feed.actively_breaking_update_ids", lookup),
    ):
        result = await feed_breaking_item_ids(
            USER_ID, [Mock(spec=StoryUpdateItem, id="u-1")], "db"
        )

    assert result == set()
    lookup.assert_not_awaited()


async def test_feed_breaking_item_ids_maps_articles_to_their_updates():
    now = datetime(2026, 12, 1, tzinfo=UTC)
    group = Mock(spec=StoryUpdateItem, id="u-group")
    article = Mock(spec=NewsEntryItem, id="e-1")
    calm = Mock(spec=NewsEntryItem, id="e-2")
    lookup = AsyncMock(return_value={"u-group", "u-of-e-1"})
    with (
        patch(
            "api.domains.ranking.service.feed.get_feed_settings",
            AsyncMock(
                return_value=FeedSettingsItem(
                    hide_paywalled=False, include_breaking_news=True
                )
            ),
        ),
        patch(
            "api.domains.ranking.service.feed.update_ids_of_entries",
            AsyncMock(return_value={"e-1": "u-of-e-1", "e-2": "u-of-e-2"}),
        ),
        patch("api.domains.ranking.service.feed.actively_breaking_update_ids", lookup),
    ):
        result = await feed_breaking_item_ids(
            USER_ID, [group, article, calm], "db", now=now
        )

    assert result == {"u-group", "e-1"}
    assert sorted(lookup.await_args.args[0]) == ["u-group", "u-of-e-1", "u-of-e-2"]
    assert lookup.await_args.args[1] == now
