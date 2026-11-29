"""Unit tests for api/domains/engagement/rules.py: the pure rules that
turn a reader's open counts into entity weights (KER-197). The 0.3 cap on
the summed weights lives in the SQL scoring expression and is covered by
tests/integration/api/domains/ranking/crud/test_scoring.py."""

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest

from api.domains.engagement.rules import (
    MAX_ENTITY_WEIGHT,
    entity_weight,
    lift,
    passes_threshold,
    rarity,
    weights_from_open_stats,
)

T0 = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)


@dataclass
class Stats:
    entity_id: str
    opened_entries: int
    stories: int
    first_opened_at: datetime
    last_opened_at: datetime
    published_entries: int


def _expected_weight(lift_value: float, rarity_value: float) -> float:
    raw = math.log(lift_value) * rarity_value
    return 0.15 * (1 - math.exp(-raw / 10.0))


# --- lift -------------------------------------------------------------------


def test_lift_is_the_share_of_opens_over_the_share_of_articles():
    # 5 of 20 opens (25%) vs 10 of 1000 articles (1%)
    assert lift(5, 20, 10, 1000) == pytest.approx(25.0)


def test_lift_is_one_when_the_reader_opens_an_entity_at_its_base_rate():
    assert lift(2, 20, 100, 1000) == pytest.approx(1.0)


def test_lift_is_zero_without_opens():
    assert lift(0, 0, 10, 1000) == 0.0


def test_lift_is_zero_when_no_article_in_the_window_mentions_the_entity():
    assert lift(3, 20, 0, 1000) == 0.0


# --- rarity -----------------------------------------------------------------


def test_rarity_is_the_inverse_document_frequency():
    assert rarity(10, 1000) == pytest.approx(math.log(100))


def test_an_entity_in_every_article_has_no_rarity():
    assert rarity(1000, 1000) == 0.0


def test_rarity_is_zero_without_articles():
    assert rarity(0, 1000) == 0.0
    assert rarity(0, 0) == 0.0


# --- threshold --------------------------------------------------------------


def test_three_stories_over_fourteen_days_pass():
    assert passes_threshold(3, T0, T0 + timedelta(days=14))


def test_two_stories_do_not_pass_however_long_the_span():
    assert not passes_threshold(2, T0, T0 + timedelta(days=29))


def test_a_span_just_under_fourteen_days_does_not_pass():
    assert not passes_threshold(5, T0, T0 + timedelta(days=14) - timedelta(seconds=1))


# --- weight -----------------------------------------------------------------


def test_weight_combines_log_lift_and_rarity():
    assert entity_weight(25.0, math.log(100)) == pytest.approx(
        _expected_weight(25.0, math.log(100))
    )
    assert entity_weight(25.0, math.log(100)) == pytest.approx(0.1159, abs=1e-4)


@pytest.mark.parametrize("lift_value", [0.0, 0.5, 1.0])
def test_no_weight_without_positive_lift(lift_value):
    assert entity_weight(lift_value, math.log(100)) == 0.0


def test_no_weight_without_rarity():
    assert entity_weight(25.0, 0.0) == 0.0


def test_a_common_entity_weighs_less_than_a_rare_one_at_the_same_lift():
    common = entity_weight(4.0, rarity(500, 1000))
    rare = entity_weight(4.0, rarity(10, 1000))
    assert 0.0 < common < rare


def test_weight_never_exceeds_the_per_entity_maximum():
    assert entity_weight(1e9, 50.0) <= MAX_ENTITY_WEIGHT


# --- weights_from_open_stats -------------------------------------------------


def test_weights_keep_only_entities_that_pass_the_threshold_and_have_lift():
    stats = [
        # passes: 3 stories over 15 days, opened 5/20 vs 10/1000
        Stats("rare", 5, 3, T0, T0 + timedelta(days=15), 10),
        # one big story: 5 opens but only 1 story
        Stats("one-story", 5, 1, T0, T0 + timedelta(days=15), 10),
        # short span: 3 stories within 5 days
        Stats("short", 5, 3, T0, T0 + timedelta(days=5), 10),
        # no lift: opened at exactly its base rate (2/20 vs 100/1000)
        Stats("base-rate", 2, 3, T0, T0 + timedelta(days=15), 100),
        # no baseline: no article in the window mentions it
        Stats("old-only", 3, 3, T0, T0 + timedelta(days=15), 0),
    ]

    weights = weights_from_open_stats(stats, total_opens=20, total_articles=1000)

    assert weights == {"rare": pytest.approx(_expected_weight(25.0, math.log(100)))}


def test_weights_are_empty_without_stats():
    assert weights_from_open_stats([], total_opens=0, total_articles=1000) == {}
