"""Pure rules of the chat limits. A reader's chat day is the UTC day: the
daily cap resets at UTC midnight."""

from datetime import UTC, datetime, time, timedelta


def chat_day_start(now: datetime) -> datetime:
    """UTC midnight at the start of `now`'s chat day."""
    return datetime.combine(now.astimezone(UTC).date(), time(), tzinfo=UTC)


def next_chat_day_start(now: datetime) -> datetime:
    """UTC midnight at the end of `now`'s chat day, when the cap resets."""
    return chat_day_start(now) + timedelta(days=1)


def questions_left_today(asked_today: int, daily_limit: int) -> int:
    """Questions a reader may still ask today; never below zero."""
    return max(daily_limit - asked_today, 0)
