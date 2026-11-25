"""Unit tests for api/services/top_stories.py. Ranking is a pure function:
no database, no mocks."""

from datetime import UTC, datetime, timedelta

import pytest

from api.services.briefing_selection import CandidateScore, Matched
from api.services.top_stories import (
    PERIOD_LIMITS,
    Period,
    TopStoryCandidate,
    rank_top_stories,
)

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


def cand(
    candidate_id: str,
    *,
    affinity: float = 0.0,
    importance: float = 0.0,
    publishers: int = 3,
    tag_ids: tuple[str, ...] = ("politics",),
    hours_old: float = 1,
    matched: Matched | None = None,
) -> TopStoryCandidate:
    return TopStoryCandidate(
        score=CandidateScore(
            candidate_id=candidate_id,
            tag_id=tag_ids[0],
            affinity=affinity,
            explicit_affinity=affinity,
            importance=importance,
            publisher_count=publishers,
            also_only=False,
            latest_entry_at=NOW - timedelta(hours=hours_old),
            matched=matched or Matched(),
        ),
        tag_ids=frozenset(tag_ids),
    )


def ids(result) -> list[str]:
    return [story.candidate_id for story in result]


@pytest.mark.parametrize("period", list(Period))
def test_empty_input_gives_an_empty_list(period):
    assert rank_top_stories([], period, muted_tag_ids=set()) == []


def test_orders_by_affinity_plus_twice_importance():
    result = rank_top_stories(
        [
            cand("a", affinity=1.0, importance=0.6),  # 2.2
            cand("b", affinity=2.0, importance=0.5),  # 3.0
            cand("c", affinity=0.5, importance=1.0),  # 2.5
            cand("d", affinity=0.0, importance=0.1),  # 0.2
        ],
        Period.DAY,
        muted_tag_ids=set(),
    )

    assert ids(result) == ["b", "c", "a", "d"]
    assert [story.score for story in result] == pytest.approx([3.0, 2.5, 2.2, 0.2])


def test_importance_alone_decides_for_a_reader_with_no_preferences():
    result = rank_top_stories(
        [
            cand("small", importance=0.2),
            cand("big", importance=0.9),
            cand("mid", importance=0.5),
        ],
        Period.DAY,
        muted_tag_ids=set(),
    )

    assert ids(result) == ["big", "mid", "small"]


def test_ties_go_to_the_story_with_the_most_recent_article():
    result = rank_top_stories(
        [
            cand("older", importance=0.5, hours_old=5),
            cand("newer", importance=0.5, hours_old=1),
        ],
        Period.DAY,
        muted_tag_ids=set(),
    )

    assert ids(result) == ["newer", "older"]


def test_full_ties_fall_back_to_candidate_id_so_the_order_is_stable():
    result = rank_top_stories(
        [cand("b", importance=0.5), cand("a", importance=0.5)],
        Period.DAY,
        muted_tag_ids=set(),
    )

    assert ids(result) == ["a", "b"]


def test_rank_is_the_one_based_position():
    result = rank_top_stories(
        [
            cand("low", importance=0.1),
            cand("high", importance=0.9),
            cand("mid", importance=0.5),
        ],
        Period.DAY,
        muted_tag_ids=set(),
    )

    assert [(s.candidate_id, s.rank) for s in result] == [
        ("high", 1),
        ("mid", 2),
        ("low", 3),
    ]


def test_day_keeps_single_publisher_stories():
    result = rank_top_stories(
        [cand("solo", publishers=1), cand("pair", publishers=2)],
        Period.DAY,
        muted_tag_ids=set(),
    )

    assert set(ids(result)) == {"solo", "pair"}


@pytest.mark.parametrize("period", [Period.WEEK, Period.MONTH])
def test_week_and_month_keep_only_stories_with_two_or_more_publishers(period):
    result = rank_top_stories(
        [
            cand("solo", publishers=1, importance=1.0),
            cand("pair", publishers=2),
            cand("many", publishers=8),
        ],
        period,
        muted_tag_ids=set(),
    )

    assert set(ids(result)) == {"pair", "many"}


def test_drops_stories_with_any_muted_topic():
    result = rank_top_stories(
        [
            cand("sport", tag_ids=("sport",), importance=0.9),
            cand("mixed", tag_ids=("politics", "sport"), importance=0.8),
            cand("politics", tag_ids=("politics",), importance=0.1),
        ],
        Period.DAY,
        muted_tag_ids={"sport"},
    )

    assert ids(result) == ["politics"]


def test_muted_stories_do_not_take_a_rank():
    result = rank_top_stories(
        [
            cand("muted", tag_ids=("sport",), importance=0.9),
            cand("kept", importance=0.1),
        ],
        Period.DAY,
        muted_tag_ids={"sport"},
    )

    assert [(s.candidate_id, s.rank) for s in result] == [("kept", 1)]


@pytest.mark.parametrize(
    ("period", "limit"), [(Period.DAY, 10), (Period.WEEK, 15), (Period.MONTH, 20)]
)
def test_per_period_limits(period, limit):
    candidates = [cand(f"c{i:02}", importance=i / 100) for i in range(30)]

    result = rank_top_stories(candidates, period, muted_tag_ids=set())

    assert PERIOD_LIMITS[period] == limit
    assert len(result) == limit
    assert ids(result)[0] == "c29"
    assert result[-1].rank == limit


def test_keeps_the_matched_facts():
    matched = Matched(tags=("Motorsport",), regions=("Greece",), entities=("FIA",))

    [story] = rank_top_stories(
        [cand("a", affinity=1.0, matched=matched)], Period.DAY, muted_tag_ids=set()
    )

    assert story.matched == matched
    assert story.candidate.score.matched == matched


def test_duplicate_candidate_ids_raise():
    with pytest.raises(ValueError, match="dup"):
        rank_top_stories([cand("dup"), cand("dup")], Period.DAY, muted_tag_ids=set())
