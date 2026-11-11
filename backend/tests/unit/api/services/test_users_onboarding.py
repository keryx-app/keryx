"""Unit tests for `complete_onboarding` (api/services/users.py)."""

from unittest.mock import AsyncMock, patch

from api.services.users import complete_onboarding


async def test_complete_onboarding_sets_the_flag_then_refreshes_the_feed_cache():
    with (
        patch(
            "api.services.users.set_user_onboarding_completed", AsyncMock()
        ) as set_flag_mock,
        patch(
            "api.services.users.refresh_rankings_after_settings_change", AsyncMock()
        ) as refresh_mock,
    ):
        await complete_onboarding("user-id", "db")

    set_flag_mock.assert_awaited_once_with("user-id", "db")
    refresh_mock.assert_awaited_once_with("user-id", "db")
