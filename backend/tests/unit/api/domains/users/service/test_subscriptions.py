"""Unit tests for api/domains/users/service/subscriptions.py, with the crud layer
mocked out."""

from unittest.mock import AsyncMock, patch

from api.domains.users.service.subscriptions import (
    PLAN_LIMITS,
    register_free_subscription,
)
from infrastructure.models.subscription import Plan


def test_every_plan_has_limits():
    assert set(PLAN_LIMITS) == set(Plan)


async def test_register_free_subscription_inserts_a_free_plan():
    with patch(
        "api.domains.users.service.subscriptions.insert_subscription", AsyncMock()
    ) as mock_insert:
        await register_free_subscription("user-id", "db")

    mock_insert.assert_awaited_once_with("user-id", Plan.FREE, "db")
