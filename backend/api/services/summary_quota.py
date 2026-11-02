"""How many summaries a user may still generate this month, based on
their plan (see api.services.subscriptions.PLAN_LIMITS)."""

import uuid
from datetime import UTC, datetime

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.subscriptions import select_subscription_by_user_id
from api.crud.summaries import count_summaries_since
from api.services.subscriptions import PLAN_LIMITS


class SummaryQuota(BaseModel):
    can_generate: bool
    used: int
    limit: int
    resets_at: datetime


class SummaryQuotaExceededError(Exception):
    def __init__(self, quota: SummaryQuota):
        super().__init__(f"Monthly summary limit reached ({quota.used}/{quota.limit})")
        self.quota = quota


class MissingSubscriptionError(Exception):
    """Every user gets a subscription on signup or seeding (KER-161), so a
    missing one is a bug to surface, not a case to default."""

    def __init__(self, user_id: uuid.UUID):
        super().__init__(f"User {user_id} has no subscription")


def compute_quota_period(now: datetime) -> tuple[datetime, datetime]:
    """The calendar month (UTC) containing `now`, as [start, end)."""
    start = now.astimezone(UTC).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


async def get_summary_quota(
    user_id: uuid.UUID, db: AsyncSession, now: datetime | None = None
) -> SummaryQuota:
    subscription = await select_subscription_by_user_id(user_id, db)
    if subscription is None:
        raise MissingSubscriptionError(user_id)

    limit = PLAN_LIMITS[subscription.plan].monthly_summaries
    period_start, period_end = compute_quota_period(now or datetime.now(UTC))
    used = await count_summaries_since(user_id, period_start, db)
    return SummaryQuota(
        can_generate=used < limit, used=used, limit=limit, resets_at=period_end
    )
