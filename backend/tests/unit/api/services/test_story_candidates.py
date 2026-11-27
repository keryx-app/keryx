"""Unit tests for the pure functions in api/services/story_candidates.py.
No database: rows are built in memory."""

import math
from datetime import UTC, datetime, timedelta

import pytest

from api.crud.story_candidates import StoryEntryRow
from api.services.story_candidates import (
    MIN_IMPORTANCE_REFERENCE,
    STORY_BOOST,
    Story,
    build_briefing_candidates,
    build_stories,
    build_story_candidates,
    compute_importance,
    compute_importance_reference,
    merge_by_story,
)

NOW = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)


def entry(
    entry_id: str,
    item_id: str,
    *,
    tag_id: str = "politics",
    source_id: str = "source-a",
    is_paywalled: bool = False,
    has_content: bool = True,
    hours_old: float = 1,
    story_id: str | None = None,
) -> StoryEntryRow:
    return StoryEntryRow(
        entry_id=entry_id,
        item_id=item_id,
        story_id=story_id or item_id,
        tag_id=tag_id,
        source_id=source_id,
        is_paywalled=is_paywalled,
        has_content=has_content,
        date=NOW - timedelta(hours=hours_old),
    )


def story(
    item_id: str,
    *,
    tag_id: str = "politics",
    sources: tuple[str, ...] = ("source-a",),
    all_paywalled: bool = False,
    any_content: bool = True,
    hours_old: float = 1,
    story_id: str | None = None,
) -> Story:
    return Story(
        item_id=item_id,
        story_id=story_id or item_id,
        tag_id=tag_id,
        source_ids=frozenset(sources),
        all_paywalled=all_paywalled,
        any_content=any_content,
        earliest_entry_at=NOW - timedelta(hours=hours_old),
        latest_entry_at=NOW - timedelta(hours=hours_old),
    )


# --- compute_importance_reference -------------------------------------------


def test_reference_is_the_floor_when_there_are_no_stories():
    assert compute_importance_reference([]) == MIN_IMPORTANCE_REFERENCE == 3.0


def test_reference_is_floored_on_a_quiet_fortnight():
    assert compute_importance_reference([1] * 100 + [2]) == 3.0


def test_reference_is_the_99th_percentile_when_above_the_floor():
    counts = list(range(1, 101))  # 1..100
    assert compute_importance_reference(counts) == pytest.approx(99.01)


# --- compute_importance -----------------------------------------------------


def test_importance_is_one_at_the_reference():
    assert compute_importance(3, 3.0) == pytest.approx(1.0)


def test_importance_is_capped_at_one():
    assert compute_importance(12, 3.0) == 1.0


def test_importance_of_a_single_source_story_with_reference_three_is_half():
    assert compute_importance(1, 3.0) == pytest.approx(math.log2(2) / math.log2(4))


# --- build_stories ------------------------------------------------------------


def test_build_stories_aggregates_entries_per_item():
    rows = [
        entry("e1", "g1", source_id="a", hours_old=5, story_id="s1"),
        entry("e2", "g1", source_id="a", hours_old=1, story_id="s1"),
        entry("e3", "g1", source_id="b", hours_old=3, story_id="s1"),
        entry("e4", "solo", source_id="c"),
    ]

    stories = {s.item_id: s for s in build_stories(rows)}

    group = stories["g1"]
    assert group.source_ids == frozenset({"a", "b"})
    assert group.earliest_entry_at == NOW - timedelta(hours=5)
    assert group.latest_entry_at == NOW - timedelta(hours=1)
    assert group.story_id == "s1"
    assert stories["solo"].story_id == "solo"


def test_build_stories_flags_paywall_and_content_across_all_entries():
    rows = [
        entry("e1", "paywalled", source_id="a", is_paywalled=True),
        entry("e2", "paywalled", source_id="b", is_paywalled=True),
        entry("e3", "mixed", source_id="a", is_paywalled=True),
        entry("e4", "mixed", source_id="c", is_paywalled=False),
        entry("e5", "no-text", has_content=False),
    ]

    stories = {s.item_id: s for s in build_stories(rows)}

    assert stories["paywalled"].all_paywalled is True
    assert stories["mixed"].all_paywalled is False
    assert stories["no-text"].any_content is False
    assert stories["mixed"].any_content is True


# --- merge_by_story (Top stories) ------------------------------------------


def test_updates_of_one_story_merge_into_the_one_with_most_publishers():
    stories = [
        story("u1", story_id="s", sources=("a",), tag_id="politics"),
        story("u2", story_id="s", sources=("a", "b"), tag_id="economy"),
        story("other", sources=("c", "d", "e")),
    ]

    assert merge_by_story(stories) == {"u1": "u2", "u2": "u2", "other": "other"}


def test_representative_ties_break_on_item_id():
    stories = [story("b", story_id="s"), story("a", story_id="s")]

    assert merge_by_story(stories) == {"a": "a", "b": "a"}


def test_a_merged_candidate_shares_its_union_of_publishers_and_dates():
    stories = [
        story("p", story_id="s", tag_id="politics", sources=("a", "b"), hours_old=10),
        story(
            "e", story_id="s", tag_id="economy", sources=("b", "c", "d"), hours_old=2
        ),
    ]

    rows = {r.item_id: r for r in build_story_candidates(stories, reference=3.0)}

    assert rows["p"].candidate_id == rows["e"].candidate_id == "e"
    assert rows["p"].publisher_count == rows["e"].publisher_count == 4
    assert rows["p"].importance == rows["e"].importance == 1.0
    assert rows["p"].tag_id == "politics"
    assert rows["e"].tag_id == "economy"
    assert rows["p"].story_id == "s"
    assert rows["p"].earliest_entry_at == NOW - timedelta(hours=10)
    assert rows["p"].latest_entry_at == NOW - timedelta(hours=2)


def test_different_stories_never_merge_however_similar():
    rows = build_story_candidates([story("a"), story("b")], reference=3.0)

    assert [r.candidate_id for r in rows] == ["a", "b"]


def test_one_free_readable_update_makes_a_merged_candidate_readable():
    stories = [
        story("p", story_id="s", all_paywalled=True),
        story("e", story_id="s", all_paywalled=False),
    ]

    rows = build_story_candidates(stories, reference=3.0)

    assert all(row.also_only is False for row in rows)


# --- build_briefing_candidates -----------------------------------------------


def test_a_lone_update_is_its_own_candidate_without_a_boost():
    [row] = build_briefing_candidates(
        [story("solo")], {"solo": {"solo": frozenset({"source-a"})}}, reference=3.0
    )

    assert row.candidate_id == "solo"
    assert row.story_id == "solo"
    assert row.publisher_count == 1
    assert row.importance == pytest.approx(0.5)
    assert row.also_only is False


def test_every_update_of_a_story_is_its_own_candidate():
    stories = [
        story("old", story_id="s", sources=("a", "b")),
        story("new", story_id="s", sources=("c",)),
    ]
    sources = {"s": {"old": frozenset({"a", "b"}), "new": frozenset({"c"})}}

    rows = {r.item_id: r for r in build_briefing_candidates(stories, sources, 3.0)}

    assert rows["old"].candidate_id == "old"
    assert rows["new"].candidate_id == "new"
    assert rows["old"].publisher_count == 2
    assert rows["new"].publisher_count == 1


def test_a_follow_up_is_boosted_by_its_storys_other_publishers():
    follow_up = story("follow-up", story_id="s", sources=("a",))
    sources = {
        "s": {
            "follow-up": frozenset({"a"}),
            # An older update outside the window; "a" is shared, so 20 count.
            "resigns": frozenset({"a", *(f"p{i}" for i in range(20))}),
        }
    }

    [row] = build_briefing_candidates([follow_up], sources, reference=3.0)

    expected = compute_importance(1, 3.0) + STORY_BOOST * compute_importance(20, 3.0)
    assert row.importance == pytest.approx(min(1.0, expected))
    assert row.publisher_count == 1


def test_the_boost_never_lifts_importance_above_one():
    big = story("u", story_id="s", sources=("a", "b", "c", "d"))
    sources = {"s": {"u": frozenset("abcd"), "other": frozenset("efgh")}}

    [row] = build_briefing_candidates([big], sources, reference=3.0)

    assert row.importance == 1.0


def test_a_briefing_candidate_is_also_only_when_paywalled_or_unreadable():
    rows = build_briefing_candidates(
        [story("paywalled", all_paywalled=True), story("no-text", any_content=False)],
        {},
        reference=3.0,
    )

    assert all(row.also_only for row in rows)
