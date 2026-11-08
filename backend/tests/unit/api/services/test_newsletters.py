"""Unit tests for api/services/newsletters.py. `compute_next_send_at` is
pure; the service functions run with the crud layer mocked out."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from api.services.newsletters import (
    compute_next_send_at,
    disable_newsletter,
    get_newsletter_preference,
    update_newsletter_preference,
)
from infrastructure.models.newsletter import NewsletterFrequency, Weekday

DAILY = NewsletterFrequency.DAILY
WEEKLY = NewsletterFrequency.WEEKLY
MONDAY, SUNDAY = Weekday.MONDAY, Weekday.SUNDAY


def utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


@pytest.mark.parametrize(
    ("frequency", "send_hour", "weekday", "timezone", "after", "expected"),
    [
        pytest.param(
            DAILY,
            7,
            None,
            "Europe/Athens",
            utc(2026, 11, 8, 3, 0),
            utc(2026, 11, 8, 5, 0),
            id="daily-later-today",
        ),
        pytest.param(
            DAILY,
            7,
            None,
            "Europe/Athens",
            utc(2026, 11, 8, 6, 0),
            utc(2026, 11, 9, 5, 0),
            id="daily-hour-already-passed-today",
        ),
        pytest.param(
            DAILY,
            7,
            None,
            "Europe/Athens",
            utc(2026, 11, 8, 5, 0),
            utc(2026, 11, 9, 5, 0),
            id="daily-strictly-after-the-current-slot",
        ),
        pytest.param(
            DAILY,
            7,
            None,
            "America/New_York",
            utc(2026, 11, 8, 10, 0),
            utc(2026, 11, 8, 12, 0),
            id="daily-west-of-utc",
        ),
        pytest.param(
            DAILY,
            7,
            None,
            "Pacific/Auckland",
            utc(2026, 11, 8, 10, 0),
            utc(2026, 11, 8, 18, 0),
            id="daily-east-of-utc-local-date-is-already-tomorrow",
        ),
        pytest.param(
            DAILY,
            0,
            None,
            "UTC",
            utc(2026, 11, 8, 0, 0),
            utc(2026, 11, 9, 0, 0),
            id="daily-midnight-utc",
        ),
        pytest.param(
            WEEKLY,
            7,
            MONDAY,
            "Europe/Athens",
            utc(2026, 11, 8, 10, 0),
            utc(2026, 11, 9, 5, 0),
            id="weekly-next-monday",
        ),
        pytest.param(
            WEEKLY,
            20,
            SUNDAY,
            "Europe/Athens",
            utc(2026, 11, 8, 10, 0),
            utc(2026, 11, 8, 18, 0),
            id="weekly-later-today",
        ),
        pytest.param(
            WEEKLY,
            7,
            SUNDAY,
            "Europe/Athens",
            utc(2026, 11, 8, 10, 0),
            utc(2026, 11, 15, 5, 0),
            id="weekly-today-but-hour-passed-is-next-week",
        ),
        pytest.param(
            DAILY,
            3,
            None,
            "Europe/Athens",
            utc(2026, 3, 28, 23, 0),
            utc(2026, 3, 29, 1, 0),
            id="spring-forward-skipped-hour-is-the-next-valid-instant",
        ),
        pytest.param(
            DAILY,
            3,
            None,
            "Europe/Athens",
            utc(2026, 10, 24, 22, 0),
            utc(2026, 10, 25, 0, 0),
            id="fall-back-repeated-hour-is-the-first-occurrence",
        ),
    ],
)
def test_compute_next_send_at(frequency, send_hour, weekday, timezone, after, expected):
    result = compute_next_send_at(frequency, send_hour, weekday, timezone, after)

    assert result == expected
    assert result.tzinfo == UTC


def test_compute_next_send_at_is_always_on_the_hour():
    result = compute_next_send_at(
        DAILY, 7, None, "Asia/Kolkata", utc(2026, 11, 8, 0, 17)
    )

    # Kolkata is +05:30, so 07:00 local is 01:30 UTC.
    assert result == utc(2026, 11, 8, 1, 30)


def test_compute_next_send_at_rejects_weekly_without_a_weekday():
    with pytest.raises(ValueError):
        compute_next_send_at(WEEKLY, 7, None, "UTC", utc(2026, 11, 8, 0, 0))


@pytest.mark.parametrize(
    ("weekday", "expected_day"),
    [
        (Weekday.MONDAY, 9),
        (Weekday.TUESDAY, 10),
        (Weekday.WEDNESDAY, 11),
        (Weekday.THURSDAY, 12),
        (Weekday.FRIDAY, 13),
        (Weekday.SATURDAY, 14),
        (Weekday.SUNDAY, 15),
    ],
)
def test_compute_next_send_at_maps_every_weekday_to_its_calendar_day(
    weekday, expected_day
):
    # From Sunday 2026-11-08 12:00 UTC, with a 07:00 UTC slot already
    # passed today, each weekday's next slot falls on a distinct date.
    result = compute_next_send_at(WEEKLY, 7, weekday, "UTC", utc(2026, 11, 8, 12, 0))

    assert result == utc(2026, 11, expected_day, 7, 0)


async def test_update_newsletter_preference_stores_the_computed_next_send():
    now = utc(2026, 11, 8, 10, 0)
    with patch(
        "api.services.newsletters.upsert_newsletter_preference",
        AsyncMock(return_value="stored-item"),
    ) as mock_upsert:
        result = await update_newsletter_preference(
            "user-id", WEEKLY, 7, MONDAY, "Europe/Athens", "db", now=now
        )

    assert result == "stored-item"
    mock_upsert.assert_awaited_once_with(
        "user-id",
        WEEKLY,
        7,
        MONDAY,
        "Europe/Athens",
        utc(2026, 11, 9, 5, 0),
        "db",
    )


async def test_update_newsletter_preference_defaults_now_to_the_current_time():
    before = datetime.now(UTC)
    with patch(
        "api.services.newsletters.upsert_newsletter_preference", AsyncMock()
    ) as mock_upsert:
        await update_newsletter_preference("user-id", DAILY, 7, None, "UTC", "db")

    next_send_at = mock_upsert.await_args.args[5]
    assert next_send_at > before
    assert (next_send_at.hour, next_send_at.minute) == (7, 0)


async def test_get_newsletter_preference_returns_the_stored_item():
    with patch(
        "api.services.newsletters.select_newsletter_preference",
        AsyncMock(return_value="stored-item"),
    ) as mock_select:
        result = await get_newsletter_preference("user-id", "db")

    assert result == "stored-item"
    mock_select.assert_awaited_once_with("user-id", "db")


async def test_disable_newsletter_deletes_the_preference():
    with patch(
        "api.services.newsletters.delete_newsletter_preference", AsyncMock()
    ) as mock_delete:
        await disable_newsletter("user-id", "db")

    mock_delete.assert_awaited_once_with("user-id", "db")
