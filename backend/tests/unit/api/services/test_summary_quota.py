"""Unit tests for api/services/summary_quota.py, with the crud layer
mocked out."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from api.services.summary_quota import (
    MissingSubscriptionError,
    compute_quota_period,
    get_summary_quota,
)
from infrastructure.models.subscription import Plan

_NOW = datetime(2026, 11, 17, 15, 30, tzinfo=UTC)


def test_quota_period_runs_from_the_first_of_this_month_to_the_first_of_next():
    assert compute_quota_period(_NOW) == (
        datetime(2026, 11, 1, tzinfo=UTC),
        datetime(2026, 12, 1, tzinfo=UTC),
    )


def test_quota_period_rolls_december_over_into_january():
    assert compute_quota_period(datetime(2026, 12, 31, 23, 59, tzinfo=UTC)) == (
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2027, 1, 1, tzinfo=UTC),
    )


def test_quota_period_at_exactly_midnight_on_the_first_starts_that_month():
    assert compute_quota_period(datetime(2026, 11, 1, tzinfo=UTC))[0] == datetime(
        2026, 11, 1, tzinfo=UTC
    )


def _patch_crud(subscription, used):
    return (
        patch(
            "api.services.summary_quota.select_subscription_by_user_id",
            AsyncMock(return_value=subscription),
        ),
        patch(
            "api.services.summary_quota.count_summaries_since",
            AsyncMock(return_value=used),
        ),
    )


async def test_quota_allows_generating_below_the_plan_limit():
    p_sub, p_count = _patch_crud(SimpleNamespace(plan=Plan.FREE), used=9)
    with p_sub, p_count as mock_count:
        quota = await get_summary_quota("user-id", "db", now=_NOW)

    assert quota.can_generate is True
    assert quota.used == 9
    assert quota.limit == 10
    assert quota.resets_at == datetime(2026, 12, 1, tzinfo=UTC)
    mock_count.assert_awaited_once_with(
        "user-id", datetime(2026, 11, 1, tzinfo=UTC), "db"
    )


async def test_quota_blocks_generating_at_the_plan_limit():
    p_sub, p_count = _patch_crud(SimpleNamespace(plan=Plan.FREE), used=10)
    with p_sub, p_count:
        quota = await get_summary_quota("user-id", "db", now=_NOW)

    assert quota.can_generate is False
    assert quota.used == 10


async def test_quota_raises_when_the_user_has_no_subscription():
    p_sub, p_count = _patch_crud(None, used=0)
    with p_sub, p_count, pytest.raises(MissingSubscriptionError):
        await get_summary_quota("user-id", "db", now=_NOW)
