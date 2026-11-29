import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.users.crud.subscriptions import insert_subscription
from infrastructure.models.subscription import Plan


@dataclass(frozen=True)
class PlanLimits:
    """What a plan allows. Empty since the on-demand summary's monthly quota
    went away (KER-183). Add a field here when a new limit is introduced."""


PLAN_LIMITS: dict[Plan, PlanLimits] = {
    Plan.FREE: PlanLimits(),
}


async def register_free_subscription(user_id: uuid.UUID, db: AsyncSession) -> None:
    """Puts a new user on the free plan. Safe to call for a user who
    already has a subscription: their existing row is left untouched."""
    await insert_subscription(user_id, Plan.FREE, db)
