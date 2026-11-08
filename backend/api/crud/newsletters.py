import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.newsletter import (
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
