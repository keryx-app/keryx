import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.subscription import Plan, Subscription


class SubscriptionItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: uuid.UUID
    plan: Plan
    created_at: datetime
    updated_at: datetime


async def insert_subscription(user_id: uuid.UUID, plan: Plan, db: AsyncSession) -> None:
    """Inserts the user's subscription, or does nothing if they already
    have one (`user_id` is unique), so callers can run it more than once."""
    stmt = (
        pg_insert(Subscription)
        .values(user_id=user_id, plan=plan)
        .on_conflict_do_nothing(index_elements=[Subscription.user_id])
    )
    await db.execute(stmt)
    await db.commit()


async def select_subscription_by_user_id(
    user_id: uuid.UUID, db: AsyncSession
) -> SubscriptionItem | None:
    result = await db.execute(
        select(Subscription).where(Subscription.user_id == user_id)
    )
    subscription = result.scalar_one_or_none()
    if subscription is None:
        return None
    return SubscriptionItem.model_validate(subscription)
