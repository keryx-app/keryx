"""Unit tests for `complete_onboarding` (api/domains/users/service/users.py).
The feed refresh after onboarding is the router's
(tests/unit/api/routers/test_users_me.py)."""

from unittest.mock import AsyncMock, patch

from api.domains.users.service.users import complete_onboarding


async def test_complete_onboarding_sets_the_flag():
    with (
        patch(
            "api.domains.users.service.users.set_user_onboarding_completed", AsyncMock()
        ) as set_flag_mock,
    ):
        await complete_onboarding("user-id", "db")

    set_flag_mock.assert_awaited_once_with("user-id", "db")
