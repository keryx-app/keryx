import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.subscriptions import insert_subscription
from infrastructure.models.subscription import Plan


@dataclass(frozen=True)
class PlanLimits:
    """What a plan allows. Add a field here when a new limit is introduced."""

    monthly_summaries: int


PLAN_LIMITS: dict[Plan, PlanLimits] = {
    Plan.FREE: PlanLimits(monthly_summaries=10),
}


async def register_free_subscription(user_id: uuid.UUID, db: AsyncSession) -> None:
    """Puts a new user on the free plan. Safe to call for a user who
    already has a subscription: their existing row is left untouched."""
    await insert_subscription(user_id, Plan.FREE, db)
