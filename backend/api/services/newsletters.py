"""Business logic for the email newsletter: when each reader's next
newsletter is due, and storing their newsletter preference (see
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
    select_newsletter_preference,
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
