"""Unit tests for the pure functions in api/services/story_candidates.py.
No database: rows are built in memory."""

import math
from datetime import UTC, datetime, timedelta

import pytest

from api.crud.story_candidates import StoryEntryRow
from api.services.story_candidates import (
    MIN_IMPORTANCE_REFERENCE,
    Story,
    build_stories,
    build_story_candidates,
    compute_importance,
    compute_importance_reference,
    merge_across_tags,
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
    embedding: list[float] | None = None,
) -> StoryEntryRow:
    return StoryEntryRow(
        entry_id=entry_id,
        item_id=item_id,
        tag_id=tag_id,
        source_id=source_id,
        is_paywalled=is_paywalled,
        has_content=has_content,
        date=NOW - timedelta(hours=hours_old),
        embedding=embedding,
    )


def story(
    item_id: str,
    *,
    tag_id: str = "politics",
    sources: tuple[str, ...] = ("source-a",),
    centroid: tuple[float, ...] | None = None,
    all_paywalled: bool = False,
    any_content: bool = True,
    hours_old: float = 1,
) -> Story:
    return Story(
        item_id=item_id,
        tag_id=tag_id,
        source_ids=frozenset(sources),
        all_paywalled=all_paywalled,
        any_content=any_content,
        earliest_entry_at=NOW - timedelta(hours=hours_old),
        latest_entry_at=NOW - timedelta(hours=hours_old),
        centroid=centroid,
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
        entry("e1", "g1", source_id="a", hours_old=5, embedding=[1.0, 0.0]),
        entry("e2", "g1", source_id="a", hours_old=1, embedding=[0.0, 1.0]),
        entry("e3", "g1", source_id="b", hours_old=3),
        entry("e4", "solo", source_id="c"),
    ]

    stories = {s.item_id: s for s in build_stories(rows)}

    group = stories["g1"]
    assert group.source_ids == frozenset({"a", "b"})
    assert group.earliest_entry_at == NOW - timedelta(hours=5)
    assert group.latest_entry_at == NOW - timedelta(hours=1)
    assert group.centroid == pytest.approx((0.5, 0.5))
    assert stories["solo"].centroid is None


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


# --- merge_across_tags ----------------------------------------------------------


def test_similar_stories_with_different_tags_merge():
    stories = [
        story("p", tag_id="politics", centroid=(1.0, 0.0)),
        story("e", tag_id="economy", centroid=(0.99, 0.05)),
    ]

    mapping = merge_across_tags(stories)

    assert mapping["p"] == mapping["e"]


def test_similar_stories_with_the_same_tag_never_merge():
    stories = [
        story("p1", tag_id="politics", centroid=(1.0, 0.0)),
        story("p2", tag_id="politics", centroid=(1.0, 0.0)),
    ]

    assert merge_across_tags(stories) == {"p1": "p1", "p2": "p2"}


def test_stories_below_the_threshold_do_not_merge():
    stories = [
        story("p", tag_id="politics", centroid=(1.0, 0.0)),
        story("e", tag_id="economy", centroid=(0.6, 0.8)),  # cosine 0.6
    ]

    assert merge_across_tags(stories) == {"p": "p", "e": "e"}


def test_stories_without_embeddings_are_never_merged():
    stories = [
        story("p", tag_id="politics", centroid=None),
        story("e", tag_id="economy", centroid=(1.0, 0.0)),
    ]

    assert merge_across_tags(stories) == {"p": "p", "e": "e"}


def test_merging_is_transitive():
    stories = [
        story("p", tag_id="politics", centroid=(1.0, 0.0, 0.0)),
        story("e", tag_id="economy", centroid=(0.9, 0.43589, 0.0)),  # 0.9 vs p
        story(
            "w", tag_id="world", centroid=(0.62, 0.78460, 0.0)
        ),  # ~0.9 vs e, 0.62 vs p
    ]

    mapping = merge_across_tags(stories)

    assert mapping["p"] == mapping["e"] == mapping["w"]


def test_representative_is_the_story_with_the_most_publishers():
    stories = [
        story("p", tag_id="politics", sources=("a",), centroid=(1.0, 0.0)),
        story("e", tag_id="economy", sources=("a", "b", "c"), centroid=(1.0, 0.0)),
    ]

    assert merge_across_tags(stories) == {"p": "e", "e": "e"}


def test_representative_ties_break_on_item_id():
    stories = [
        story("zz", tag_id="politics", centroid=(1.0, 0.0)),
        story("aa", tag_id="economy", centroid=(1.0, 0.0)),
    ]

    assert merge_across_tags(stories) == {"zz": "aa", "aa": "aa"}


def test_pairs_across_row_blocks_still_merge(monkeypatch):
    monkeypatch.setattr("api.services.story_candidates._MERGE_BLOCK_ROWS", 2)
    stories = [
        story("s0", tag_id="politics", centroid=(1.0, 0.0, 0.0, 0.0)),
        story("s1", tag_id="economy", centroid=(0.0, 1.0, 0.0, 0.0)),
        story("s2", tag_id="world", centroid=(0.0, 0.0, 1.0, 0.0)),
        story("s3", tag_id="science", centroid=(0.0, 1.0, 0.0, 0.0)),
        story("s4", tag_id="economy", centroid=(1.0, 0.0, 0.0, 0.0)),
    ]

    assert merge_across_tags(stories) == {
        "s0": "s0",  # merged with s4 (block 0 x block 2)
        "s1": "s1",  # merged with s3 (block 0 x block 1)
        "s2": "s2",
        "s3": "s1",
        "s4": "s0",
    }


def test_a_zero_vector_story_never_merges():
    stories = [
        story("z", tag_id="politics", centroid=(0.0, 0.0)),
        story("e", tag_id="economy", centroid=(1.0, 0.0)),
        story("w", tag_id="world", centroid=(0.0, 0.0)),
    ]

    assert merge_across_tags(stories) == {"z": "z", "e": "e", "w": "w"}


# --- build_story_candidates -------------------------------------------------------


def test_a_merged_candidate_shares_its_union_of_publishers_and_dates():
    stories = [
        story(
            "p",
            tag_id="politics",
            sources=("a", "b"),
            centroid=(1.0, 0.0),
            hours_old=10,
        ),
        story(
            "e",
            tag_id="economy",
            sources=("b", "c", "d"),
            centroid=(1.0, 0.0),
            hours_old=2,
        ),
    ]

    rows = {r.item_id: r for r in build_story_candidates(stories, reference=3.0)}

    assert rows["p"].candidate_id == rows["e"].candidate_id == "e"
    assert rows["p"].publisher_count == rows["e"].publisher_count == 4
    assert rows["p"].importance == rows["e"].importance == 1.0
    assert rows["p"].tag_id == "politics"
    assert rows["e"].tag_id == "economy"
    assert rows["p"].earliest_entry_at == NOW - timedelta(hours=10)
    assert rows["p"].latest_entry_at == NOW - timedelta(hours=2)


def test_a_standalone_story_is_its_own_candidate():
    [row] = build_story_candidates([story("solo")], reference=3.0)

    assert row.candidate_id == "solo"
    assert row.publisher_count == 1
    assert row.importance == pytest.approx(0.5)
    assert row.also_only is False


def test_a_candidate_is_also_only_when_every_source_is_paywalled():
    [row] = build_story_candidates([story("s", all_paywalled=True)], reference=3.0)

    assert row.also_only is True


def test_a_candidate_is_also_only_when_no_entry_has_readable_text():
    [row] = build_story_candidates([story("s", any_content=False)], reference=3.0)

    assert row.also_only is True


def test_one_free_readable_story_makes_a_merged_candidate_readable():
    stories = [
        story("p", tag_id="politics", all_paywalled=True, centroid=(1.0, 0.0)),
        story("e", tag_id="economy", all_paywalled=False, centroid=(1.0, 0.0)),
    ]

    rows = build_story_candidates(stories, reference=3.0)

    assert all(row.also_only is False for row in rows)
