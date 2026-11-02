"""Unit tests for api/services/subscriptions.py, with the crud layer
mocked out."""

from unittest.mock import AsyncMock, patch

from api.services.subscriptions import PLAN_LIMITS, register_free_subscription
from infrastructure.models.subscription import Plan


def test_every_plan_has_limits():
    assert set(PLAN_LIMITS) == set(Plan)


def test_free_plan_allows_ten_summaries_a_month():
    assert PLAN_LIMITS[Plan.FREE].monthly_summaries == 10


async def test_register_free_subscription_inserts_a_free_plan():
    with patch(
        "api.services.subscriptions.insert_subscription", AsyncMock()
    ) as mock_insert:
        await register_free_subscription("user-id", "db")

    mock_insert.assert_awaited_once_with("user-id", Plan.FREE, "db")
