"""Unit tests for api/domains/chat/rules/limits.py."""

from datetime import UTC, datetime, timedelta, timezone

from api.domains.chat.rules.limits import (
    chat_day_start,
    next_chat_day_start,
    questions_left_today,
)


def test_the_chat_day_starts_at_utc_midnight():
    now = datetime(2026, 12, 19, 15, 30, tzinfo=UTC)

    assert chat_day_start(now) == datetime(2026, 12, 19, tzinfo=UTC)
    assert next_chat_day_start(now) == datetime(2026, 12, 20, tzinfo=UTC)


def test_the_chat_day_follows_utc_not_the_given_timezone():
    # 01:00 in Athens on the 20th is still the 19th in UTC.
    athens = timezone(timedelta(hours=2))
    now = datetime(2026, 12, 20, 1, 0, tzinfo=athens)

    assert chat_day_start(now) == datetime(2026, 12, 19, tzinfo=UTC)
    assert next_chat_day_start(now) == datetime(2026, 12, 20, tzinfo=UTC)


def test_exactly_midnight_starts_a_new_day():
    midnight = datetime(2026, 12, 20, tzinfo=UTC)

    assert chat_day_start(midnight) == midnight
    assert next_chat_day_start(midnight) == datetime(2026, 12, 21, tzinfo=UTC)


def test_questions_left_today_never_goes_below_zero():
    assert questions_left_today(0, 30) == 30
    assert questions_left_today(29, 30) == 1
    assert questions_left_today(30, 30) == 0
    assert questions_left_today(31, 30) == 0
