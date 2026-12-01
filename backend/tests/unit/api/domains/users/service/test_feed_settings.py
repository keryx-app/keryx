"""Unit tests for api/domains/users/service/feed_settings.py: which changes
need the reader's feed rebuilt. The crud calls are mocked."""

from unittest.mock import AsyncMock, patch

from api.domains.users.service.feed_settings import set_feed_settings
from api.domains.users.types import FeedSettingsItem

MODULE = "api.domains.users.service.feed_settings"
USER_ID = "user-1"


async def _set(before, after, **changes):
    with (
        patch(f"{MODULE}.select_user_feed_settings", AsyncMock(return_value=before)),
        patch(
            f"{MODULE}.update_user_feed_settings", AsyncMock(return_value=after)
        ) as store,
    ):
        result = await set_feed_settings(USER_ID, "db", **changes)
    return result, store


async def test_turning_breaking_news_off_changes_ranking():
    before = FeedSettingsItem(hide_paywalled=False, include_breaking_news=True)
    after = FeedSettingsItem(hide_paywalled=False, include_breaking_news=False)

    result, store = await _set(before, after, include_breaking_news=False)

    assert result.settings == after
    assert result.changes_ranking is True
    store.assert_awaited_once_with(
        USER_ID, "db", hide_paywalled=None, include_breaking_news=False
    )


async def test_saving_the_same_breaking_value_does_not_change_ranking():
    same = FeedSettingsItem(hide_paywalled=False, include_breaking_news=True)

    result, _ = await _set(same, same, include_breaking_news=True)

    assert result.changes_ranking is False


async def test_hide_paywalled_never_changes_ranking():
    before = FeedSettingsItem(hide_paywalled=False, include_breaking_news=True)
    after = FeedSettingsItem(hide_paywalled=True, include_breaking_news=True)

    result, _ = await _set(before, after, hide_paywalled=True)

    assert result.changes_ranking is False
