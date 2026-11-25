"""Unit tests for api/services/briefing_selection.py. Pure functions: no
database, no mocks."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from api.services.briefing_selection import (
    DEFAULT_THRESHOLDS,
    BriefingTier,
    CandidateScore,
    Matched,
    explain_selection,
    select_briefing,
)

NOW = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)


def cand(
    candidate_id: str,
    *,
    affinity: float = 0.0,
    explicit_affinity: float | None = None,
    importance: float = 0.0,
    tag_id: str = "politics",
    publishers: int = 3,
    also_only: bool = False,
    hours_old: float = 1,
    matched: Matched | None = None,
) -> CandidateScore:
    return CandidateScore(
        candidate_id=candidate_id,
        tag_id=tag_id,
        affinity=affinity,
        explicit_affinity=affinity if explicit_affinity is None else explicit_affinity,
        importance=importance,
        publisher_count=publishers,
        also_only=also_only,
        latest_entry_at=NOW - timedelta(hours=hours_old),
        matched=matched or Matched(),
    )


def ids_in(result, tier: BriefingTier) -> list[str]:
    return [item.candidate_id for item in result if item.tier == tier]


def test_empty_input_gives_an_empty_briefing():
    assert select_briefing([]) == []


def test_lead_takes_the_top_two_by_affinity_plus_twice_importance():
    result = select_briefing(
        [
            cand("a", affinity=1.0, importance=0.6),  # 2.2
            cand("b", affinity=2.0, importance=0.5),  # 3.0
            cand("c", affinity=0.5, importance=1.0),  # 2.5
            cand("d", affinity=3.0, importance=0.4),  # importance too low for lead
        ]
    )

    assert ids_in(result, BriefingTier.LEAD) == ["b", "c"]
    assert ids_in(result, BriefingTier.TOPICS) == ["d", "a"]
    assert [(i.candidate_id, i.position) for i in result] == [
        ("b", 1),
        ("c", 2),
        ("d", 3),
        ("a", 4),
    ]


def test_lead_needs_positive_affinity_when_anything_qualifies():
    result = select_briefing(
        [
            cand("big-unrelated", affinity=0.0, importance=1.0),
            cand("small-relevant", affinity=0.1, importance=0.5),
        ]
    )

    assert ids_in(result, BriefingTier.LEAD) == ["small-relevant"]
    assert ids_in(result, BriefingTier.WORLD) == ["big-unrelated"]


def test_lead_falls_back_to_importance_when_nothing_matches_the_reader():
    result = select_briefing(
        [
            cand("w", importance=1.0),
            cand("x", importance=0.9),
            cand("y", importance=0.6),
            cand("z", importance=0.4),
        ]
    )

    assert ids_in(result, BriefingTier.LEAD) == ["w", "x"]
    assert ids_in(result, BriefingTier.WORLD) == []
    assert ids_in(result, BriefingTier.ALSO) == ["y", "z"]


def test_a_learned_signal_alone_keeps_the_biggest_stories_fallback():
    """KER-197: the learned signal raises `affinity` but not
    `explicit_affinity`. A reader who follows nothing still gets the biggest
    stories as lead, with the big-story copy, never "Picked by what you
    follow."."""
    result = select_briefing(
        [
            cand("big", importance=1.0, publishers=9),
            cand(
                "learned",
                affinity=0.3,
                explicit_affinity=0.0,
                importance=0.5,
                publishers=2,
            ),
        ]
    )

    lead = [item for item in result if item.tier == BriefingTier.LEAD]
    assert [item.candidate_id for item in lead] == ["big", "learned"]
    assert [item.why for item in lead] == [
        "Shown because it is one of the biggest stories today, "
        "covered by 9 sources. It is outside your topics.",
        "Shown because it is one of the biggest stories today, "
        "covered by 2 sources. It is outside your topics.",
    ]


def test_explicit_affinity_still_gates_the_lead_with_a_learned_signal_on_top():
    result = select_briefing(
        [
            cand("big", importance=1.0, publishers=9),
            cand(
                "followed",
                affinity=0.4,
                explicit_affinity=0.1,
                importance=0.5,
                publishers=2,
            ),
        ]
    )

    lead = [item for item in result if item.tier == BriefingTier.LEAD]
    assert [item.candidate_id for item in lead] == ["followed"]
    assert lead[0].affinity == 0.4
    assert lead[0].why == "Picked by what you follow."


def test_lead_fallback_still_needs_importance_of_at_least_half():
    result = select_briefing([cand("z", importance=0.49)])

    assert ids_in(result, BriefingTier.LEAD) == []
    assert ids_in(result, BriefingTier.ALSO) == ["z"]


def test_topics_need_affinity_of_at_least_one():
    result = select_briefing(
        [cand("almost", affinity=0.99), cand("enough", affinity=1.0)]
    )

    assert ids_in(result, BriefingTier.TOPICS) == ["enough"]
    assert ids_in(result, BriefingTier.ALSO) == ["almost"]


def test_topics_hold_at_most_five():
    result = select_briefing([cand(f"t{n}", affinity=float(n)) for n in range(1, 8)])

    assert ids_in(result, BriefingTier.TOPICS) == ["t7", "t6", "t5", "t4", "t3"]
    assert ids_in(result, BriefingTier.ALSO) == ["t2", "t1"]


def test_world_takes_four_big_stories_with_at_most_one_per_tag():
    result = select_briefing(
        [
            cand("lead", affinity=1.0, importance=0.5, tag_id="lead-tag"),
            cand("a1", importance=1.0, tag_id="A"),
            cand("a2", importance=0.95, tag_id="A"),
            cand("b", importance=0.9, tag_id="B"),
            cand("c", importance=0.8, tag_id="C"),
            cand("d", importance=0.75, tag_id="D"),
            cand("e", importance=0.72, tag_id="E"),
            cand("f", importance=0.69, tag_id="F"),
        ]
    )

    assert ids_in(result, BriefingTier.LEAD) == ["lead"]
    assert ids_in(result, BriefingTier.WORLD) == ["a1", "b", "c", "d"]
    assert ids_in(result, BriefingTier.ALSO) == ["a2", "e", "f"]


def test_also_only_candidates_only_reach_also():
    result = select_briefing(
        [
            cand("paywalled", affinity=5.0, importance=1.0, also_only=True),
            cand("readable", affinity=1.0, importance=0.5),
        ]
    )

    assert ids_in(result, BriefingTier.LEAD) == ["readable"]
    assert ids_in(result, BriefingTier.TOPICS) == []
    assert ids_in(result, BriefingTier.WORLD) == []
    assert ids_in(result, BriefingTier.ALSO) == ["paywalled"]


def test_leftovers_go_to_none_without_a_position_and_are_capped():
    thresholds = replace(DEFAULT_THRESHOLDS, also_max=1, none_max=2)

    result = select_briefing(
        [cand(f"i{n}", importance=n / 10) for n in range(1, 5)], thresholds
    )

    assert ids_in(result, BriefingTier.ALSO) == ["i4"]
    assert ids_in(result, BriefingTier.NONE) == ["i3", "i2"]
    assert [i.position for i in result if i.tier == BriefingTier.NONE] == [None, None]
    assert "i1" not in {i.candidate_id for i in result}


def test_each_candidate_appears_once_and_positions_are_consecutive():
    result = select_briefing(
        [cand(f"c{n}", affinity=n % 3, importance=(n % 5) / 4) for n in range(40)]
    )

    ids = [i.candidate_id for i in result]
    assert len(ids) == len(set(ids))
    positions = [i.position for i in result if i.tier != BriefingTier.NONE]
    assert positions == list(range(1, len(positions) + 1))


def test_ties_break_on_newest_article_then_on_id():
    result = select_briefing(
        [
            cand("old", affinity=1.0, hours_old=5),
            cand("new", affinity=1.0, hours_old=1),
            cand("b", affinity=1.0, hours_old=3),
            cand("a", affinity=1.0, hours_old=3),
        ]
    )

    assert ids_in(result, BriefingTier.TOPICS) == ["new", "a", "b", "old"]


def test_custom_thresholds_are_respected():
    thresholds = replace(DEFAULT_THRESHOLDS, topics_min_affinity=2.0)

    result = select_briefing([cand("mid", affinity=1.5)], thresholds)

    assert ids_in(result, BriefingTier.TOPICS) == []
    assert ids_in(result, BriefingTier.ALSO) == ["mid"]


def test_items_carry_their_scores():
    [item] = select_briefing([cand("only", affinity=1.25, importance=0.3)])

    assert item.affinity == 1.25
    assert item.importance == 0.3


def test_why_lists_tags_then_regions_then_entities():
    candidate = cand(
        "c",
        matched=Matched(
            tags=("Motorsport",), regions=("Europe",), entities=("Formula 1",)
        ),
    )

    assert explain_selection(candidate, BriefingTier.TOPICS) == (
        "Matched: Motorsport (Priority), Europe (a region you follow), "
        "and you follow Formula 1."
    )


def test_why_with_two_parts_uses_comma_and():
    candidate = cand(
        "c", matched=Matched(tags=("Motorsport",), entities=("Formula 1",))
    )

    assert explain_selection(candidate, BriefingTier.LEAD) == (
        "Matched: Motorsport (Priority), and you follow Formula 1."
    )


def test_why_flags_a_single_source_in_lead_and_topics():
    candidate = cand("c", publishers=1, matched=Matched(regions=("Denmark",)))

    assert explain_selection(candidate, BriefingTier.TOPICS) == (
        "Matched: Denmark (a region you follow). Only one source so far."
    )


def test_why_for_a_big_story_outside_the_readers_settings():
    candidate = cand("c", publishers=14)

    expected = (
        "Shown because it is one of the biggest stories today, "
        "covered by 14 sources. It is outside your topics."
    )
    assert explain_selection(candidate, BriefingTier.WORLD) == expected
    assert explain_selection(candidate, BriefingTier.LEAD) == expected


def test_why_for_a_big_story_says_source_in_the_singular():
    candidate = cand("c", publishers=1)

    assert explain_selection(candidate, BriefingTier.WORLD) == (
        "Shown because it is one of the biggest stories today, "
        "covered by 1 source. It is outside your topics."
    )


def test_why_for_a_world_story_that_also_matched():
    candidate = cand("c", publishers=6, matched=Matched(regions=("Europe",)))

    assert explain_selection(candidate, BriefingTier.WORLD) == (
        "Matched: Europe (a region you follow). "
        "It also ranks among the biggest stories today."
    )


def test_why_for_a_lead_picked_by_affinity_with_nothing_matched():
    candidate = cand("c", affinity=0.3, publishers=2)

    assert explain_selection(candidate, BriefingTier.LEAD) == (
        "Picked by what you follow."
    )


def test_why_for_a_lead_with_only_a_learned_signal_is_the_big_story_sentence():
    candidate = cand("c", affinity=0.3, explicit_affinity=0.0, publishers=2)

    assert explain_selection(candidate, BriefingTier.LEAD) == (
        "Shown because it is one of the biggest stories today, "
        "covered by 2 sources. It is outside your topics."
    )


def test_why_for_a_topic_with_nothing_matched():
    assert explain_selection(cand("c"), BriefingTier.TOPICS) == (
        "Picked by what you follow."
    )


def test_also_and_none_have_no_why():
    candidate = cand("c", matched=Matched(tags=("Politics",)))

    assert explain_selection(candidate, BriefingTier.ALSO) is None
    assert explain_selection(candidate, BriefingTier.NONE) is None


def test_duplicate_candidate_ids_are_rejected():
    with pytest.raises(ValueError, match="a"):
        select_briefing([cand("a", affinity=1.0), cand("a", importance=1.0)])


def test_select_briefing_fills_in_the_why_line():
    result = select_briefing(
        [
            cand("lead", affinity=1.0, importance=0.5, matched=Matched(tags=("AI",))),
            cand("extra", affinity=0.2),
        ]
    )

    whys = {item.candidate_id: item.why for item in result}
    assert whys == {"lead": "Matched: AI (Priority).", "extra": None}
