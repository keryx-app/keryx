import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.newsletter import (
    NewsletterDelivery,
    NewsletterDeliveryStatus,
    NewsletterFrequency,
    NewsletterPreference,
    Weekday,
)


class NewsletterPreferenceItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    frequency: NewsletterFrequency
    send_hour: int
    weekday: Weekday | None
    timezone: str
    next_send_at: datetime
    created_at: datetime
    updated_at: datetime


class NewsletterDeliveryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: uuid.UUID
    scheduled_for: datetime
    summary_id: str | None
    status: NewsletterDeliveryStatus
    resend_id: str | None
    error: str | None
    created_at: datetime
    sent_at: datetime | None


async def select_newsletter_preference(
    user_id: uuid.UUID, db: AsyncSession
) -> NewsletterPreferenceItem | None:
    result = await db.execute(
        select(NewsletterPreference).where(NewsletterPreference.user_id == user_id)
    )
    preference = result.scalar_one_or_none()
    if preference is None:
        return None
    return NewsletterPreferenceItem.model_validate(preference)


async def upsert_newsletter_preference(
    user_id: uuid.UUID,
    frequency: NewsletterFrequency,
    send_hour: int,
    weekday: Weekday | None,
    timezone: str,
    next_send_at: datetime,
    db: AsyncSession,
) -> NewsletterPreferenceItem:
    """Inserts the user's newsletter preference, or replaces every field of
    the existing one (`user_id` is the primary key)."""
    values = {
        "frequency": frequency,
        "send_hour": send_hour,
        "weekday": weekday,
        "timezone": timezone,
        "next_send_at": next_send_at,
    }
    stmt = (
        pg_insert(NewsletterPreference)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(
            index_elements=[NewsletterPreference.user_id],
            set_={**values, "updated_at": func.now()},
        )
        .returning(NewsletterPreference)
        # The row may already be in this session's identity map (e.g. from
        # an earlier select); make RETURNING overwrite it, not the reverse.
        .execution_options(populate_existing=True)
    )
    result = await db.execute(stmt)
    item = NewsletterPreferenceItem.model_validate(result.scalar_one())
    await db.commit()
    return item


async def delete_newsletter_preference(user_id: uuid.UUID, db: AsyncSession) -> None:
    """Turns the user's newsletter off. A no-op if it is already off."""
    await db.execute(
        delete(NewsletterPreference).where(NewsletterPreference.user_id == user_id)
    )
    await db.commit()


async def select_due_newsletter_preferences(
    now: datetime, db: AsyncSession
) -> list[NewsletterPreferenceItem]:
    """Locks and returns every preference whose `next_send_at` is at or
    before `now`. Rows another transaction has locked are skipped
    (`SKIP LOCKED`), so two overlapping scheduler runs never claim the same
    reader. Does not commit: the locks last until the caller commits."""
    result = await db.execute(
        select(NewsletterPreference)
        .where(NewsletterPreference.next_send_at <= now)
        .order_by(NewsletterPreference.next_send_at)
        .with_for_update(skip_locked=True)
        # The session may hold stale copies of these rows; read the locked
        # versions instead.
        .execution_options(populate_existing=True)
    )
    return [
        NewsletterPreferenceItem.model_validate(preference)
        for preference in result.scalars()
    ]


async def insert_newsletter_delivery(
    user_id: uuid.UUID, scheduled_for: datetime, db: AsyncSession
) -> str | None:
    """Records a pending delivery for `scheduled_for` and returns its id, or
    `None` when that reader already has one for that slot. Does not
    commit."""
    result = await db.execute(
        pg_insert(NewsletterDelivery)
        .values(
            id=str(uuid.uuid4()),
            user_id=user_id,
            scheduled_for=scheduled_for,
            status=NewsletterDeliveryStatus.PENDING,
        )
        .on_conflict_do_nothing(
            constraint="uq_newsletter_deliveries_user_id_scheduled_for"
        )
        .returning(NewsletterDelivery.id)
    )
    return result.scalar_one_or_none()


async def update_newsletter_next_send_at(
    user_id: uuid.UUID, next_send_at: datetime, db: AsyncSession
) -> None:
    """Moves a reader's next send to `next_send_at`. Does not commit."""
    await db.execute(
        update(NewsletterPreference)
        .where(NewsletterPreference.user_id == user_id)
        # An explicit updated_at suppresses onupdate: it stays "when the reader
        # last changed their preference", not "when the scheduler last ran".
        .values(next_send_at=next_send_at, updated_at=NewsletterPreference.updated_at)
    )


async def select_newsletter_delivery(
    delivery_id: str, db: AsyncSession
) -> NewsletterDeliveryItem | None:
    result = await db.execute(
        select(NewsletterDelivery).where(NewsletterDelivery.id == delivery_id)
    )
    delivery = result.scalar_one_or_none()
    return (
        NewsletterDeliveryItem.model_validate(delivery)
        if delivery is not None
        else None
    )


async def update_newsletter_delivery_summary(
    delivery_id: str, summary_id: str, db: AsyncSession
) -> None:
    """Links the summary written for this delivery."""
    await db.execute(
        update(NewsletterDelivery)
        .where(NewsletterDelivery.id == delivery_id)
        .values(summary_id=summary_id)
    )
    await db.commit()


async def update_newsletter_delivery_outcome(
    delivery_id: str,
    status: NewsletterDeliveryStatus,
    db: AsyncSession,
    *,
    error: str | None = None,
    resend_id: str | None = None,
) -> bool:
    """Moves a pending delivery to `status`, recording `error` and
    `resend_id`, and `sent_at` for a sent one. Only a pending delivery
    changes, so a finished one is never overwritten by a late retry or
    failure handler. Returns whether it changed."""
    values: dict = {"status": status, "error": error, "resend_id": resend_id}
    if status == NewsletterDeliveryStatus.SENT:
        values["sent_at"] = func.now()
    result = await db.execute(
        update(NewsletterDelivery)
        .where(
            NewsletterDelivery.id == delivery_id,
            NewsletterDelivery.status == NewsletterDeliveryStatus.PENDING,
        )
        .values(**values)
    )
    await db.commit()
    return result.rowcount == 1
