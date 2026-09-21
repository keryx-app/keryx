"""Unit tests for api/services/summaries.py. Pure-logic pieces
(`compute_summary_window`, candidate ranking/dedup) are tested directly with
no mocking; anything that touches the database or the LLM is tested with
those dependencies mocked, matching tests/unit/api/services/test_tagging.py.
"""

from datetime import UTC, datetime, timedelta

from api.crud.summaries import SummaryCandidateItem
from api.services.summaries import (
    _MAX_SUMMARY_TOPICS,
    _is_stale_from_age,
    _is_stale_from_preferences,
    _rank_and_dedupe_candidates,
    compute_summary_window,
)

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


def make_candidate(
    key: str, tag_id: str, source_count: int, hours_ago: float
) -> SummaryCandidateItem:
    return SummaryCandidateItem(
        item_key=key,
        tag_id=tag_id,
        source_count=source_count,
        most_recent_date=_NOW - timedelta(hours=hours_ago),
        entry_ids=[f"{key}-entry"],
    )


def test_rank_and_dedupe_orders_by_source_count_descending():
    candidates = [
        make_candidate("low", "tag-1", source_count=1, hours_ago=1),
        make_candidate("high", "tag-2", source_count=5, hours_ago=1),
    ]

    ranked = _rank_and_dedupe_candidates(candidates)

    assert [c.item_key for c in ranked] == ["high", "low"]


def test_rank_and_dedupe_breaks_source_count_ties_by_recency():
    candidates = [
        make_candidate("older", "tag-1", source_count=2, hours_ago=5),
        make_candidate("newer", "tag-2", source_count=2, hours_ago=1),
    ]

    ranked = _rank_and_dedupe_candidates(candidates)

    assert [c.item_key for c in ranked] == ["newer", "older"]


def test_rank_and_dedupe_keeps_only_the_top_candidate_per_tag():
    candidates = [
        make_candidate("f1-big", "motorsport", source_count=4, hours_ago=1),
        make_candidate("f1-small", "motorsport", source_count=1, hours_ago=1),
    ]

    ranked = _rank_and_dedupe_candidates(candidates)

    assert [c.item_key for c in ranked] == ["f1-big"]


def test_rank_and_dedupe_caps_at_max_summary_topics():
    candidates = [
        make_candidate(f"tag-{i}", f"tag-{i}", source_count=1, hours_ago=1)
        for i in range(_MAX_SUMMARY_TOPICS + 2)
    ]

    ranked = _rank_and_dedupe_candidates(candidates)

    assert len(ranked) == _MAX_SUMMARY_TOPICS


def test_is_stale_from_age_fires_past_six_hours():
    completed_at = _NOW - timedelta(hours=7)

    assert _is_stale_from_age(completed_at, _NOW) is True


def test_is_stale_from_age_does_not_fire_before_six_hours():
    completed_at = _NOW - timedelta(hours=5)

    assert _is_stale_from_age(completed_at, _NOW) is False


def test_is_stale_from_preferences_fires_when_changed_after_creation():
    created_at = _NOW - timedelta(hours=2)
    preferences_updated_at = _NOW - timedelta(hours=1)

    assert _is_stale_from_preferences(preferences_updated_at, created_at) is True


def test_is_stale_from_preferences_does_not_fire_when_changed_before_creation():
    created_at = _NOW - timedelta(hours=1)
    preferences_updated_at = _NOW - timedelta(hours=2)

    assert _is_stale_from_preferences(preferences_updated_at, created_at) is False


def test_is_stale_from_preferences_does_not_fire_when_never_changed():
    created_at = _NOW - timedelta(hours=1)

    assert _is_stale_from_preferences(None, created_at) is False
