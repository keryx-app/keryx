"""Unit tests for api/services/briefing_pool.py. Pure functions, no
database."""

from datetime import UTC, datetime, timedelta

from api.crud.briefing_scores import EntryAffinityRow, EntryMatchRow
from api.crud.story_candidates import StoryCandidateRow
from api.services.briefing_pool import (
    ShownItem,
    best_entries,
    build_pool,
    compute_draft_window_start,
    group_candidates,
    to_briefing_items,
)
from api.services.briefing_selection import BriefingTier, Matched, SelectedItem

NOW = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)
WINDOW_START = NOW - timedelta(hours=24)


def row(
    item_id: str,
    *,
    candidate_id: str | None = None,
    tag_id: str = "politics",
    publishers: int = 2,
    importance: float = 0.6,
    also_only: bool = False,
    earliest_hours: float = 5,
    latest_hours: float = 1,
    story_id: str | None = None,
) -> StoryCandidateRow:
    return StoryCandidateRow(
        item_id=item_id,
        story_id=story_id or item_id,
        candidate_id=candidate_id or item_id,
        tag_id=tag_id,
        publisher_count=publishers,
        importance=importance,
        also_only=also_only,
        earliest_entry_at=NOW - timedelta(hours=earliest_hours),
        latest_entry_at=NOW - timedelta(hours=latest_hours),
    )


def affinity(
    entry_id: str,
    item_id: str,
    score: float,
    hours_old: float = 1,
    *,
    explicit: float | None = None,
):
    return EntryAffinityRow(
        entry_id=entry_id,
        item_id=item_id,
        affinity=score,
        explicit_affinity=score if explicit is None else explicit,
        date=NOW - timedelta(hours=hours_old),
    )


def pool_for(
    rows,
    *,
    affinities=(),
    matches=None,
    muted=(),
    muted_items=(),
    shown=(),
    start=WINDOW_START,
):
    groups = group_candidates(list(rows))
    best = best_entries(groups, list(affinities))
    return build_pool(
        groups,
        best,
        matches or {},
        set(muted),
        list(shown),
        start,
        NOW,
        muted_item_ids=frozenset(muted_items),
    )


# --- compute_draft_window_start ------------------------------------------------


def test_window_starts_24h_ago_for_a_reader_who_never_opened_one():
    assert compute_draft_window_start(None, NOW) == NOW - timedelta(hours=24)


def test_window_starts_at_the_last_open():
    opened = NOW - timedelta(hours=2)
    assert compute_draft_window_start(opened, NOW) == opened


def test_window_never_starts_more_than_72h_ago():
    opened = NOW - timedelta(days=5)
    assert compute_draft_window_start(opened, NOW) == NOW - timedelta(hours=72)


# --- group_candidates / best_entries ---------------------------------------------


def test_merged_rows_become_one_group_with_the_representatives_tag():
    groups = group_candidates(
        [
            row("econ", candidate_id="pol", tag_id="economy"),
            row("pol", tag_id="politics"),
        ]
    )

    group = groups["pol"]
    assert group.item_ids == ("econ", "pol")
    assert group.tag_ids == frozenset({"economy", "politics"})
    assert group.representative_tag_id == "politics"


def test_best_entry_is_the_highest_affinity_across_merged_stories():
    groups = group_candidates([row("pol"), row("econ", candidate_id="pol")])

    best = best_entries(
        groups,
        [
            affinity("e1", "pol", 0.5),
            affinity("e2", "econ", 1.5),
            affinity("e3", "unknown-story", 9.0),
        ],
    )

    assert best["pol"].entry_id == "e2"
    assert set(best) == {"pol"}


def test_best_entry_ties_break_on_newer_article_then_entry_id():
    groups = group_candidates([row("s")])

    newer = best_entries(
        groups, [affinity("old", "s", 1.0, hours_old=5), affinity("new", "s", 1.0, 1)]
    )
    same_time = best_entries(
        groups, [affinity("b", "s", 1.0, 2), affinity("a", "s", 1.0, 2)]
    )

    assert newer["s"].entry_id == "new"
    assert same_time["s"].entry_id == "a"


def test_an_article_repeated_across_rows_is_scored_once():
    # An entry in two groups yields two rows for the same candidate.
    groups = group_candidates(
        [row("pol"), row("pol", candidate_id="pol"), row("econ", candidate_id="pol")]
    )

    group = groups["pol"]
    assert group.item_ids == ("econ", "pol")
    best = best_entries(
        groups, [affinity("e1", "pol", 0.5), affinity("e1", "pol", 0.5)]
    )
    assert best["pol"].entry_id == "e1"


# --- build_pool ------------------------------------------------------------------


def test_pool_scores_a_candidate_from_its_best_article():
    matches = {"e2": EntryMatchRow(tags=["AI"], regions=["France"], entities=["NATO"])}

    [candidate] = pool_for(
        [row("s", publishers=3, importance=0.9, also_only=True)],
        affinities=[affinity("e1", "s", 0.2), affinity("e2", "s", 1.4)],
        matches=matches,
    )

    score = candidate.score
    assert score.candidate_id == "s"
    assert score.tag_id == "politics"
    assert score.affinity == 1.4
    assert score.importance == 0.9
    assert score.publisher_count == 3
    assert score.also_only is True
    assert score.latest_entry_at == NOW - timedelta(hours=1)
    assert score.matched == Matched(
        tags=("AI",), regions=("France",), entities=("NATO",)
    )
    assert candidate.merged_item_ids == ("s",)


def test_explicit_affinity_comes_from_the_best_article():
    [candidate] = pool_for(
        [row("s")],
        affinities=[
            affinity("e1", "s", 0.2, explicit=0.2),
            affinity("e2", "s", 0.3, explicit=0.0),
        ],
    )

    assert candidate.score.affinity == 0.3
    assert candidate.score.explicit_affinity == 0.0


def test_a_candidate_without_scored_articles_has_zero_affinity():
    [candidate] = pool_for([row("s")])

    assert candidate.score.affinity == 0.0
    assert candidate.score.explicit_affinity == 0.0
    assert candidate.score.matched == Matched()


def test_any_muted_tag_drops_a_merged_candidate():
    pool = pool_for(
        [
            row("pol", tag_id="politics"),
            row("sport", candidate_id="pol", tag_id="sport"),
            row("other", tag_id="economy"),
        ],
        muted={"sport"},
    )

    assert [c.score.candidate_id for c in pool] == ["other"]


def test_a_muted_entity_on_any_merged_story_drops_the_candidate():
    pool = pool_for(
        [
            row("pol"),
            row("pol-2", candidate_id="pol"),
            row("other"),
        ],
        muted_items={"pol-2"},
    )

    assert [c.score.candidate_id for c in pool] == ["other"]


def test_followed_entities_reach_the_candidates_matched():
    pool = pool_for(
        [row("pol")],
        affinities=[affinity("e1", "pol", 1.0)],
        matches={"e1": EntryMatchRow(entities=["Formula 1"])},
    )

    assert pool[0].score.matched == Matched(entities=("Formula 1",))


def test_candidates_outside_the_window_are_dropped():
    pool = pool_for(
        [
            row("too-old", earliest_hours=40, latest_hours=30),
            row("inside", earliest_hours=30, latest_hours=2),
        ]
    )

    assert [c.score.candidate_id for c in pool] == ["inside"]


def test_a_candidate_starting_after_the_window_end_is_dropped():
    groups = group_candidates([row("s", earliest_hours=1, latest_hours=0.5)])
    pool = build_pool(
        groups,
        {},
        {},
        set(),
        [],
        NOW - timedelta(hours=10),
        NOW - timedelta(hours=2),
    )

    assert pool == []


def test_a_shown_update_stays_out_however_many_publishers_join():
    shown = [ShownItem(merged_item_ids=frozenset({"old-rep", "s"}))]

    pool = pool_for([row("s", publishers=40)], shown=shown)

    assert pool == []


def test_a_new_update_of_a_shown_story_comes_back():
    shown = [ShownItem(merged_item_ids=frozenset({"resigns"}))]

    pool = pool_for(
        [
            row("resigns", story_id="huang", publishers=20),
            row("rejoins", story_id="huang", publishers=3),
        ],
        shown=shown,
    )

    assert [c.score.candidate_id for c in pool] == ["rejoins"]


def test_overlap_is_matched_on_any_member_not_just_the_representative():
    shown = [ShownItem(merged_item_ids=frozenset({"econ"}))]

    pool = pool_for([row("pol"), row("econ", candidate_id="pol")], shown=shown)

    assert pool == []


def test_one_item_per_story_keeps_the_most_important_update():
    pool = pool_for(
        [
            row("minor", story_id="huang", importance=0.4, latest_hours=1),
            row("major", story_id="huang", importance=0.8, latest_hours=6),
            row("other", importance=0.3),
        ]
    )

    assert [c.score.candidate_id for c in pool] == ["major", "other"]


def test_equally_important_updates_of_a_story_keep_the_newer_one():
    pool = pool_for(
        [
            row("older", story_id="huang", latest_hours=6),
            row("newer", story_id="huang", latest_hours=1),
        ]
    )

    assert [c.score.candidate_id for c in pool] == ["newer"]


def test_a_muted_update_leaves_the_storys_other_update_eligible():
    pool = pool_for(
        [
            row("muted", story_id="huang", tag_id="sport", importance=0.9),
            row("kept", story_id="huang", importance=0.2),
        ],
        muted={"sport"},
    )

    assert [c.score.candidate_id for c in pool] == ["kept"]


def test_is_new_when_the_earliest_article_is_inside_the_window():
    pool = pool_for([row("fresh", earliest_hours=3), row("ongoing", earliest_hours=48)])

    flags = {c.score.candidate_id: c.is_new for c in pool}
    assert flags == {"fresh": True, "ongoing": False}


# --- to_briefing_items -----------------------------------------------------------


def test_briefing_items_combine_selection_and_pool_details():
    [candidate] = pool_for(
        [row("pol"), row("econ", candidate_id="pol", publishers=2)],
        affinities=[affinity("e1", "pol", 1.0)],
        matches={"e1": EntryMatchRow(tags=["AI"])},
    )
    selected = [
        SelectedItem(
            candidate_id="pol",
            tier=BriefingTier.LEAD,
            position=1,
            affinity=1.0,
            importance=0.6,
            why="Matched: AI (Priority).",
        )
    ]

    [item] = to_briefing_items([candidate], selected)

    assert item.candidate_id == "pol"
    assert item.merged_item_ids == ["econ", "pol"]
    assert item.tier == BriefingTier.LEAD
    assert item.position == 1
    assert item.publisher_count == 2
    assert item.matched == {"tags": ["AI"], "regions": [], "entities": []}
    assert item.why == "Matched: AI (Priority)."
    assert item.is_new is True
