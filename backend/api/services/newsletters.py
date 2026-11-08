"""Business logic for the email newsletter: when each reader's next
newsletter is due, storing their newsletter preference, and the hourly run
that turns due preferences into deliveries (see
docs/superpowers/specs/2026-11-08-newsletter-design.md).

All timezone and DST handling lives in `compute_next_send_at`, so the rest
of the system only ever compares UTC instants.
"""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.newsletters import (
    NewsletterPreferenceItem,
    delete_newsletter_preference,
    insert_newsletter_delivery,
    select_due_newsletter_preferences,
    select_newsletter_preference,
    update_newsletter_next_send_at,
    upsert_newsletter_preference,
)
from infrastructure.models.newsletter import NewsletterFrequency, Weekday

_DAYS_TO_SEARCH = 8
"""Today plus a full week: enough to reach any weekly slot, including
today's weekday when today's hour has already passed."""

_PYTHON_WEEKDAY: dict[Weekday, int] = {
    Weekday.MONDAY: 0,
    Weekday.TUESDAY: 1,
    Weekday.WEDNESDAY: 2,
    Weekday.THURSDAY: 3,
    Weekday.FRIDAY: 4,
    Weekday.SATURDAY: 5,
    Weekday.SUNDAY: 6,
}
"""`Weekday` to Python's `date.weekday()` numbering. The only place
weekday numbers exist; everything else uses `Weekday` names."""


def _local_slot_in_utc(day: date, send_hour: int, zone: ZoneInfo) -> datetime:
    """`send_hour:00` on `day` in `zone`, as UTC. Uses `fold=0` (the
    default), which resolves both DST edge cases the way the spec asks: an
    hour skipped by spring-forward maps to the instant the clocks jump (the
    next valid instant), and an hour repeated by fall-back maps to its first
    occurrence."""
    return datetime.combine(day, time(send_hour), tzinfo=zone).astimezone(UTC)


def compute_next_send_at(
    frequency: NewsletterFrequency,
    send_hour: int,
    weekday: Weekday | None,
    timezone: str,
    after: datetime,
) -> datetime:
    """The first local `send_hour:00` in `timezone` -- on `weekday` for
    weekly -- strictly after `after`, in UTC. `after` must be
    timezone-aware."""
    if frequency == NewsletterFrequency.WEEKLY and weekday is None:
        raise ValueError("A weekly newsletter needs a weekday")

    zone = ZoneInfo(timezone)
    local_today = after.astimezone(zone).date()
    for offset in range(_DAYS_TO_SEARCH):
        day = local_today + timedelta(days=offset)
        if (
            frequency == NewsletterFrequency.WEEKLY
            and day.weekday() != _PYTHON_WEEKDAY[weekday]
        ):
            continue
        candidate = _local_slot_in_utc(day, send_hour, zone)
        if candidate > after:
            return candidate
    raise AssertionError("unreachable: every schedule has a slot within 8 days")


async def get_newsletter_preference(
    user_id: uuid.UUID, db: AsyncSession
) -> NewsletterPreferenceItem | None:
    """The user's newsletter preference, or `None` when it is off."""
    return await select_newsletter_preference(user_id, db)


async def update_newsletter_preference(
    user_id: uuid.UUID,
    frequency: NewsletterFrequency,
    send_hour: int,
    weekday: Weekday | None,
    timezone: str,
    db: AsyncSession,
    now: datetime | None = None,
) -> NewsletterPreferenceItem:
    """Turns the newsletter on or changes its schedule, recomputing when it
    is next due. Callers validate `timezone`, `send_hour` and `weekday`
    (api/routers/users_me/schemas.py). Deliberately leaves
    `User.preferences_updated_at` alone: the newsletter doesn't change the
    feed, so it must not mark on-demand summaries stale."""
    next_send_at = compute_next_send_at(
        frequency, send_hour, weekday, timezone, after=now or datetime.now(UTC)
    )
    return await upsert_newsletter_preference(
        user_id, frequency, send_hour, weekday, timezone, next_send_at, db
    )


async def disable_newsletter(user_id: uuid.UUID, db: AsyncSession) -> None:
    """Turns the newsletter off. A no-op if it is already off."""
    await delete_newsletter_preference(user_id, db)


async def schedule_due_newsletters(now: datetime, db: AsyncSession) -> list[str]:
    """Records one pending delivery for every reader whose newsletter is due
    at `now` and moves each of them to their following slot. Returns the ids
    of the deliveries this run inserted.

    Runs as one transaction: the due rows stay locked until the commit, and
    rows another run already holds are skipped, so overlapping runs never
    double-schedule. A slot that already has a delivery inserts nothing but
    still advances. The next slot is computed from `now`, not from the slot
    that came due, so a reader missed by several runs gets one late
    newsletter instead of one per missed slot."""
    delivery_ids: list[str] = []
    for preference in await select_due_newsletter_preferences(now, db):
        delivery_id = await insert_newsletter_delivery(
            preference.user_id, preference.next_send_at, db
        )
        if delivery_id is not None:
            delivery_ids.append(delivery_id)
        next_send_at = compute_next_send_at(
            preference.frequency,
            preference.send_hour,
            preference.weekday,
            preference.timezone,
            after=now,
        )
        await update_newsletter_next_send_at(preference.user_id, next_send_at, db)
    await db.commit()
    return delivery_ids
