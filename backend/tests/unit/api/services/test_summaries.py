"""Unit tests for api/services/summaries.py. Pure-logic pieces
(`compute_summary_window`, candidate ranking/dedup) are tested directly with
no mocking; anything that touches the database or the LLM is tested with
those dependencies mocked, matching tests/unit/api/services/test_tagging.py.
"""

from datetime import UTC, datetime, timedelta

from api.services.summaries import compute_summary_window

_NOW = datetime(2026, 9, 20, 12, 0, tzinfo=UTC)


def test_frequent_visitor_gets_the_twelve_hour_floor():
    last_seen_at = _NOW - timedelta(hours=2)

    window_start, window_end = compute_summary_window(last_seen_at, _NOW)

    assert window_start == _NOW - timedelta(hours=12)
    assert window_end == _NOW


def test_normal_visitor_gets_their_actual_elapsed_time():
    last_seen_at = _NOW - timedelta(hours=20)

    window_start, window_end = compute_summary_window(last_seen_at, _NOW)

    assert window_start == _NOW - timedelta(hours=20)
    assert window_end == _NOW


def test_lapsed_visitor_is_capped_at_seven_days():
    last_seen_at = _NOW - timedelta(days=30)

    window_start, _window_end = compute_summary_window(last_seen_at, _NOW)

    assert window_start == _NOW - timedelta(days=7)


def test_never_seen_before_is_capped_at_seven_days():
    window_start, _window_end = compute_summary_window(None, _NOW)

    assert window_start == _NOW - timedelta(days=7)


def test_visitor_at_exactly_the_twelve_hour_floor():
    last_seen_at = _NOW - timedelta(hours=12)

    window_start, _window_end = compute_summary_window(last_seen_at, _NOW)

    assert window_start == _NOW - timedelta(hours=12)


def test_visitor_at_exactly_the_seven_day_cap():
    last_seen_at = _NOW - timedelta(days=7)

    window_start, _window_end = compute_summary_window(last_seen_at, _NOW)

    assert window_start == _NOW - timedelta(days=7)
