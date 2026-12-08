"""Unit tests for api/domains/ranking/service/top_stories.py. Ranking and assembly are
pure
functions; `get_top_stories` runs with its CRUD mocked."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from api.domains.ranking.crud.scoring import BREAKING_WEIGHT, SAVED_STORY_WEIGHT
from api.domains.ranking.rules.top_stories import (
    MAX_ARTICLES,
    PERIOD_LIMITS,
    RankedStory,
    TopStoryCandidate,
    assemble_top_story_items,
    breaking_candidate_ids,
    build_top_story_candidates,
    rank_top_stories,
    split_entries_by_period,
)
from api.domains.ranking.service.scoring import CandidateGroup, CandidateScore, Matched
from api.domains.ranking.service.top_stories import (
    compute_top_story_candidates,
    find_top_story_update_ids,
    get_top_stories,
)
from api.domains.ranking.types import (
    EntryAffinityRow,
    EntryMatchRow,
    Period,
    StoryCandidateRow,
    StoryEntryRow,
)
from api.domains.stories.types import RegionChipRow, StoryArticleRow, StoryTextRow
from api.domains.users.types import FeedSettingsItem

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


def cand(
    candidate_id: str,
    *,
    story_id: str | None = None,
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
        story_id=story_id or candidate_id,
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


# --- Building candidates ---------------------------------------------------


def group(
    candidate_id: str,
    *,
    item_ids: tuple[str, ...] | None = None,
    tag_ids: tuple[str, ...] = ("politics",),
    publishers: int = 3,
    importance: float = 0.6,
    earliest_hours: float = 30,
    latest_hours: float = 1,
) -> CandidateGroup:
    return CandidateGroup(
        candidate_id=candidate_id,
        item_ids=item_ids or (candidate_id,),
        tag_ids=frozenset(tag_ids),
        representative_tag_id=tag_ids[0],
        publisher_count=publishers,
        importance=importance,
        also_only=False,
        earliest_entry_at=NOW - timedelta(hours=earliest_hours),
        latest_entry_at=NOW - timedelta(hours=latest_hours),
    )


def affinity(candidate_id: str, entry_id: str, value: float) -> EntryAffinityRow:
    return EntryAffinityRow(
        entry_id=entry_id,
        item_id=candidate_id,
        affinity=value,
        explicit_affinity=value,
        date=NOW,
    )


def test_candidates_carry_the_groups_fields_and_the_best_affinity():
    groups = {
        "a": group("a", tag_ids=("politics", "economy"), publishers=4),
        "b": group("b"),
    }

    candidates = build_top_story_candidates(
        groups, {"a": affinity("a", "e1", 1.5)}, muted_item_ids=set()
    )

    a, b = candidates
    assert a.score.candidate_id == "a"
    assert a.score.affinity == 1.5
    assert a.score.publisher_count == 4
    assert a.score.importance == 0.6
    assert a.score.latest_entry_at == NOW - timedelta(hours=1)
    assert a.tag_ids == frozenset({"politics", "economy"})
    assert b.score.affinity == 0.0


def test_candidates_with_a_muted_entity_story_are_left_out():
    groups = {
        "a": group("a", item_ids=("a", "merged")),
        "b": group("b"),
    }

    candidates = build_top_story_candidates(groups, {}, muted_item_ids={"merged"})

    assert [c.score.candidate_id for c in candidates] == ["b"]


# --- Assembling items ------------------------------------------------------


def article(
    entry_id: str,
    *,
    item_id: str = "a",
    hours_old: float = 1,
    source: str = "BBC",
    paywalled: bool = False,
    headline: str | None = "Update headline",
) -> StoryArticleRow:
    return StoryArticleRow(
        entry_id=entry_id,
        item_id=item_id,
        title=f"Title {entry_id}",
        url=f"https://example.com/{entry_id}",
        date=NOW - timedelta(hours=hours_old),
        source_id=f"src-{source}",
        source_name=source,
        is_paywalled=paywalled,
        headline=headline,
        tag_id="politics",
        tag_title="Politics",
    )


def ranked(candidate_id: str, rank: int = 1) -> RankedStory:
    return RankedStory(candidate=cand(candidate_id), rank=rank, score=1.0)


def text(item_id: str, headline: str | None, summary: str | None) -> StoryTextRow:
    return StoryTextRow(
        item_id=item_id,
        headline=headline,
        summary=summary,
        publisher_count=2,
        generated_at=NOW,
        failed_at=None,
    )


def assemble(
    ranked_stories,
    groups,
    articles,
    *,
    best=None,
    matches=None,
    regions=None,
    texts=None,
):
    return assemble_top_story_items(
        ranked_stories,
        groups,
        best or {},
        matches or {},
        articles,
        regions or {},
        texts or {},
    )


def test_an_item_carries_rank_title_dates_and_representative():
    [item] = assemble(
        [ranked("a", rank=3)],
        {"a": group("a", earliest_hours=30, latest_hours=1)},
        [article("e1", hours_old=1), article("e2", hours_old=5, source="Reuters")],
    )

    assert item.candidate_id == "a"
    assert item.rank == 3
    assert item.title == "Update headline"
    assert item.first_seen_at == NOW - timedelta(hours=30)
    assert item.last_updated_at == NOW - timedelta(hours=1)
    assert item.representative_entry_id == "e1"
    assert item.publisher_count == 2
    assert item.is_paywalled is False


def test_a_standalone_story_is_titled_by_its_article():
    [item] = assemble([ranked("a")], {"a": group("a")}, [article("e1", headline=None)])

    assert item.title == "Title e1"


def test_headline_and_summary_come_from_story_texts_when_there_is_a_headline():
    groups = {"a": group("a"), "b": group("b"), "c": group("c")}
    articles = [
        article("e1", item_id="a"),
        article("e2", item_id="b"),
        article("e3", item_id="c"),
    ]
    texts = {
        "a": text("a", "Generated", "A summary."),
        "b": text("b", None, None),
    }

    a, b, c = assemble(
        [ranked("a", 1), ranked("b", 2), ranked("c", 3)], groups, articles, texts=texts
    )

    assert (a.headline, a.summary) == ("Generated", "A summary.")
    assert (b.headline, b.summary) == (None, None)
    assert (c.headline, c.summary) == (None, None)


def test_publishers_hold_at_most_three_ordered_by_newest_article():
    articles = [
        article("e1", source="Old", hours_old=10),
        article("e2", source="Newest", hours_old=1),
        article("e3", source="Mid", hours_old=4),
        article("e4", source="Newer", hours_old=2),
        article("e5", source="Newest", hours_old=8),
    ]

    [item] = assemble([ranked("a")], {"a": group("a")}, articles)

    assert item.publishers == ["Newest", "Newer", "Mid"]
    assert item.publisher_count == 4


def test_articles_are_capped_and_newest_first_across_merged_stories():
    articles = [article(f"a{i:02}", item_id="a", hours_old=i * 2) for i in range(8)] + [
        article(f"m{i:02}", item_id="merged", hours_old=i * 2 + 1) for i in range(8)
    ]

    [item] = assemble(
        [ranked("a")], {"a": group("a", item_ids=("a", "merged"))}, articles
    )

    assert len(item.articles) == MAX_ARTICLES
    dates = [a.date for a in item.articles]
    assert dates == sorted(dates, reverse=True)
    assert item.articles[0].entry_id == "a00"
    assert item.articles[1].entry_id == "m00"


def test_matched_comes_from_the_best_articles_facts():
    [item] = assemble(
        [ranked("a")],
        {"a": group("a")},
        [article("e1")],
        best={"a": affinity("a", "e1", 2.0)},
        matches={"e1": EntryMatchRow(tags=["Politics"], entities=["FIA"])},
    )

    assert item.matched.tags == ["Politics"]
    assert item.matched.entities == ["FIA"]
    assert item.matched.regions == []


def test_regions_and_tags_follow_the_story_view_chips():
    [item] = assemble(
        [ranked("a")],
        {"a": group("a")},
        [article("e1"), article("e2")],
        regions={
            "e1": [RegionChipRow(id="gr", name="Greece")],
            "e2": [RegionChipRow(id="gr", name="Greece")],
        },
    )

    assert [(t.id, t.title) for t in item.tags] == [("politics", "Politics")]
    assert [(r.id, r.name) for r in item.regions] == [("gr", "Greece")]


def test_a_story_without_articles_is_left_out():
    items = assemble(
        [ranked("gone", 1), ranked("a", 2)],
        {"gone": group("gone"), "a": group("a")},
        [article("e1", item_id="a")],
    )

    assert [i.candidate_id for i in items] == ["a"]


# --- Splitting entries by period -------------------------------------------


def candidate_entry(item_id: str, source: str, hours_old: float):
    return StoryEntryRow(
        entry_id=f"{item_id}-{source}",
        item_id=item_id,
        tag_id="politics",
        source_id=source,
        is_paywalled=False,
        has_content=True,
        date=NOW - timedelta(hours=hours_old),
        embedding=None,
    )


def test_split_keeps_each_story_whose_latest_entry_is_in_the_window():
    entries = [
        candidate_entry("today", "bbc", 2),
        candidate_entry("this-week", "bbc", 3 * 24),
        candidate_entry("this-month", "bbc", 20 * 24),
    ]

    split = split_entries_by_period(entries, NOW)

    items = {p: {e.item_id for e in rows} for p, rows in split.items()}
    assert items == {
        Period.DAY: {"today"},
        Period.WEEK: {"today", "this-week"},
        Period.MONTH: {"today", "this-week", "this-month"},
    }


def test_split_keeps_a_stories_older_entries_with_it():
    entries = [
        candidate_entry("long", "bbc", 2),
        candidate_entry("long", "reuters", 10 * 24),
    ]

    split = split_entries_by_period(entries, NOW)

    assert [e.entry_id for e in split[Period.DAY]] == ["long-bbc", "long-reuters"]


# --- compute_top_story_candidates --------------------------------------------


async def test_compute_writes_one_set_per_period_from_one_load():
    entries = [
        candidate_entry("big", "bbc", 2),
        candidate_entry("big", "reuters", 3),
        candidate_entry("old", "bbc", 10 * 24),
    ]
    module = "api.domains.ranking.service.top_stories"
    with (
        patch(f"{module}.select_story_publisher_counts", AsyncMock(return_value=[])),
        patch(
            f"{module}.select_story_entries", AsyncMock(return_value=entries)
        ) as load,
        patch(f"{module}.replace_top_story_candidates", AsyncMock()) as replace,
    ):
        written = await compute_top_story_candidates(NOW, "db")

    load.assert_awaited_once_with(NOW - timedelta(days=30), "db")
    sets, computed_at, _ = replace.await_args.args
    assert computed_at == NOW
    assert {p: [r.item_id for r in rows] for p, rows in sets.items()} == {
        "day": ["big"],
        "week": ["big"],
        "month": ["big", "old"],
    }
    assert sets["day"][0].publisher_count == 2
    assert written == 4


# --- get_top_stories ---------------------------------------------------------


def stored(item_id: str, publishers: int, importance: float, hours_old: float):
    return StoryCandidateRow(
        item_id=item_id,
        candidate_id=item_id,
        tag_id="politics",
        publisher_count=publishers,
        importance=importance,
        also_only=False,
        earliest_entry_at=NOW - timedelta(hours=hours_old + 2),
        latest_entry_at=NOW - timedelta(hours=hours_old),
    )


COMPUTED_AT = NOW - timedelta(minutes=10)


@pytest.fixture
def crud():
    module = "api.domains.ranking.service.top_stories"
    mocks = {
        "select_top_candidates_computed_at": AsyncMock(return_value=COMPUTED_AT),
        "select_top_story_candidates": AsyncMock(
            return_value=[stored("big", 3, 0.9, 2), stored("small", 1, 0.3, 1)]
        ),
        "select_top_candidate_entry_affinities": AsyncMock(return_value=[]),
        "muted_entity_ids": AsyncMock(return_value=[]),
        "select_item_ids_with_entities": AsyncMock(return_value=set()),
        "muted_tag_ids": AsyncMock(return_value=[]),
        "story_articles": AsyncMock(
            side_effect=lambda item_ids, db: [
                article(f"{i}-1", item_id=i) for i in item_ids
            ]
        ),
        "subject_regions": AsyncMock(return_value={}),
        "story_texts": AsyncMock(return_value={}),
        "select_story_timelines": AsyncMock(return_value={}),
        "bookmarked_story_ids": AsyncMock(return_value=set()),
        "select_entry_match_facts": AsyncMock(return_value={}),
        "get_feed_settings": AsyncMock(
            return_value=FeedSettingsItem(
                hide_paywalled=False, include_breaking_news=True
            )
        ),
        "actively_breaking_update_ids": AsyncMock(return_value=set()),
    }
    patches = [patch(f"{module}.{name}", mock) for name, mock in mocks.items()]
    for p in patches:
        p.start()
    yield mocks
    for p in patches:
        p.stop()


async def test_get_top_stories_ranks_the_periods_stored_set(crud):
    result = await get_top_stories("user-id", Period.DAY, "db", now=NOW)

    assert result.period == Period.DAY
    assert [(i.candidate_id, i.rank) for i in result.items] == [
        ("big", 1),
        ("small", 2),
    ]
    crud["select_top_story_candidates"].assert_awaited_once_with("day", "db")
    crud["select_top_candidate_entry_affinities"].assert_awaited_once_with(
        "day", "user-id", "db"
    )


async def test_get_top_stories_window_ends_when_the_set_was_computed(crud):
    result = await get_top_stories("user-id", Period.WEEK, "db", now=NOW)

    assert result.window_end == COMPUTED_AT
    assert result.window_start == COMPUTED_AT - timedelta(days=7)
    assert [i.candidate_id for i in result.items] == ["big"]


async def test_get_top_stories_before_any_set_is_computed_is_empty(crud):
    crud["select_top_candidates_computed_at"].return_value = None
    crud["select_top_story_candidates"].return_value = []

    result = await get_top_stories("user-id", Period.MONTH, "db", now=NOW)

    assert result.items == []
    assert result.window_end == NOW
    assert result.window_start == NOW - timedelta(days=30)


async def test_get_top_stories_drops_muted_topics_and_entities(crud):
    crud["muted_entity_ids"].return_value = ["entity-1"]
    crud["select_item_ids_with_entities"].return_value = {"big"}

    result = await get_top_stories("user-id", Period.DAY, "db", now=NOW)

    assert [i.candidate_id for i in result.items] == ["small"]
    crud["select_item_ids_with_entities"].assert_awaited_once_with(["entity-1"], "db")


async def test_get_top_stories_loads_match_facts_only_for_the_winners(crud):
    crud["select_top_candidate_entry_affinities"].return_value = [
        affinity("big", "big-bbc", 1.0),
        affinity("small", "small-bbc", 0.5),
    ]

    await get_top_stories("user-id", Period.WEEK, "db", now=NOW)

    crud["select_entry_match_facts"].assert_awaited_once_with(
        ["big-bbc"], "user-id", "db"
    )


async def test_get_top_stories_logs_its_duration_by_period(crud, caplog):
    caplog.set_level("INFO", logger="api.domains.ranking.service.top_stories")

    await get_top_stories("user-id", Period.MONTH, "db", now=NOW)

    assert "Top stories computed (period=month, personalized=True) in" in caplog.text


async def test_unpersonalized_ranks_by_importance_alone(crud):
    # Personalized, a strong interest lifts the small story above the big one.
    crud["select_top_candidate_entry_affinities"].return_value = [
        affinity("small", "small-bbc", 2.0),
    ]
    personal = await get_top_stories("user-id", Period.DAY, "db", now=NOW)
    assert [i.candidate_id for i in personal.items] == ["small", "big"]

    result = await get_top_stories(
        "user-id", Period.DAY, "db", now=NOW, personalized=False
    )

    assert [(i.candidate_id, i.rank) for i in result.items] == [
        ("big", 1),
        ("small", 2),
    ]


async def test_unpersonalized_loads_no_affinities_or_match_facts(crud):
    result = await get_top_stories(
        "user-id", Period.DAY, "db", now=NOW, personalized=False
    )

    crud["select_top_candidate_entry_affinities"].assert_not_awaited()
    crud["select_entry_match_facts"].assert_not_awaited()
    assert all(
        (i.matched.tags, i.matched.regions, i.matched.entities) == ([], [], [])
        for i in result.items
    )


async def test_unpersonalized_still_drops_muted_topics_and_entities(crud):
    crud["select_top_story_candidates"].return_value = [
        stored("big", 3, 0.9, 2),
        stored("small", 1, 0.3, 1),
        stored("other", 2, 0.5, 1),
    ]
    crud["muted_entity_ids"].return_value = ["entity-1"]
    crud["select_item_ids_with_entities"].return_value = {"big"}
    crud["muted_tag_ids"].return_value = ["politics"]

    result = await get_top_stories(
        "user-id", Period.DAY, "db", now=NOW, personalized=False
    )

    assert result.items == []


# --- find_top_story_update_ids (KER-236) -------------------------------------

READER_1 = uuid.UUID("00000000-0000-0000-0000-000000000001")
READER_2 = uuid.UUID("00000000-0000-0000-0000-000000000002")


async def test_find_update_ids_collects_every_periods_ranked_updates(crud):
    # Week and month drop "small" (one publisher); day keeps both.
    result = await find_top_story_update_ids([READER_1], "db")

    assert result == ["big", "small"]
    assert crud["select_top_story_candidates"].await_count == len(Period)


async def test_find_update_ids_covers_both_personalized_and_unpersonalized(crud):
    # 25 one-publisher stories: Day shows 10. A strong interest pulls the
    # weakest into the reader's own list; unpersonalized shows the 10 biggest.
    crud["select_top_story_candidates"].return_value = [
        stored(f"s{i:02}", 1, i / 100, 1) for i in range(25)
    ]
    crud["select_top_candidate_entry_affinities"].return_value = [
        affinity("s00", "s00-bbc", 5.0),
    ]

    result = await find_top_story_update_ids([READER_1], "db")

    assert result == sorted(["s00"] + [f"s{i:02}" for i in range(15, 25)])


async def test_find_update_ids_leaves_out_what_each_reader_muted(crud):
    crud["muted_tag_ids"].side_effect = lambda user_id, db: (
        ["politics"] if user_id == READER_1 else []
    )

    assert await find_top_story_update_ids([READER_1], "db") == []
    assert await find_top_story_update_ids([READER_1, READER_2], "db") == [
        "big",
        "small",
    ]


async def test_find_update_ids_loads_each_periods_set_once_for_all_readers(crud):
    await find_top_story_update_ids([str(READER_1), READER_2], "db")

    assert crud["select_top_story_candidates"].await_count == len(Period)
    readers = {
        call.args[1]
        for call in crud["select_top_candidate_entry_affinities"].await_args_list
    }
    assert readers == {READER_1, READER_2}


async def test_find_update_ids_for_no_readers_loads_nothing(crud):
    assert await find_top_story_update_ids([], "db") == []
    crud["select_top_story_candidates"].assert_not_awaited()


# --- Whole stories: period and earlier updates (KER-225) ---------------------

from api.domains.ranking.rules.top_stories import (  # noqa: E402
    MAX_EARLIER_UPDATES,
    earlier_updates,
    period_updates,
)
from api.domains.ranking.types import (  # noqa: E402
    StoryTimelineRow,
    StoryTimelineUpdateRow,
)

WEEK_START = NOW - timedelta(days=7)


def timeline(
    *updates, title="Jensen Huang scandal at Nvidia", story_id="story-x", tldr=None
):
    """`updates` are `(update_id, headline, days_old)`."""
    return StoryTimelineRow(
        story_id=story_id,
        title=title,
        tldr=tldr,
        updates=sorted(
            (
                StoryTimelineUpdateRow(
                    id=update_id,
                    headline=headline,
                    first_entry_at=NOW - timedelta(days=days_old),
                )
                for update_id, headline, days_old in updates
            ),
            key=lambda u: u.first_entry_at,
        ),
    )


def story_group(candidate_id, item_ids, story_id):
    base = group(candidate_id, item_ids=item_ids)
    return CandidateGroup(**{**base.__dict__, "story_id": story_id})


def test_period_updates_are_oldest_first_with_in_window_dates_and_publishers():
    articles = [
        article("old", item_id="u1", hours_old=24 * 9, source="AP"),
        article("u1a", item_id="u1", hours_old=24 * 4, source="BBC"),
        article("u1b", item_id="u1", hours_old=24 * 3, source="Reuters"),
        article("u2a", item_id="u2", hours_old=2, source="BBC"),
    ]
    story = timeline(("u1", "Senators demand inquiry", 9), ("u2", "Huang returns", 0))

    updates = period_updates(
        ("u2", "u1"),
        articles,
        WEEK_START,
        {"u2": text("u2", "Huang returns", "The board reinstated him.")},
        story,
    )

    assert [u.id for u in updates] == ["u1", "u2"]
    assert updates[0].headline == "Senators demand inquiry"
    # The 9-day-old article is outside the week: neither its date nor its
    # publisher counts.
    assert updates[0].date == NOW - timedelta(days=4)
    assert updates[0].publisher_count == 2
    assert updates[0].summary is None
    assert updates[1].summary == "The board reinstated him."


def test_a_period_update_without_a_timeline_falls_back_to_its_articles():
    [update] = period_updates(
        ("u1",),
        [article("e1", item_id="u1", headline=None)],
        WEEK_START,
        {},
        None,
    )

    assert update.headline == "Title e1"


def test_earlier_updates_are_the_latest_before_the_window_newest_first():
    story = timeline(
        ("u0", "First", 20),
        ("u1", "Resigns", 12),
        ("u2", "Senators react", 9),
        ("u3", "Returns", 1),
    )

    updates = earlier_updates(story, WEEK_START, shown_ids={"u3"})

    assert [u.id for u in updates] == ["u2", "u1"]
    assert len(updates) == MAX_EARLIER_UPDATES
    assert updates[0].date == NOW - timedelta(days=9)


def test_an_update_shown_in_the_period_is_never_an_earlier_one():
    story = timeline(("u1", "Resigns", 9), ("u2", "Returns", 1))

    assert earlier_updates(story, WEEK_START, shown_ids={"u1", "u2"}) == []
    assert earlier_updates(None, WEEK_START, shown_ids=set()) == []


def test_an_item_is_titled_by_its_story_and_carries_its_arc():
    story = timeline(
        ("u0", "Resigns", 10), ("u1", "Senators react", 3), ("u2", "Returns", 0)
    )

    [item] = assemble_top_story_items(
        [ranked("u2")],
        {"u2": story_group("u2", ("u1", "u2"), "story-x")},
        {},
        {},
        [
            article("a1", item_id="u1", hours_old=24 * 3),
            article("a2", item_id="u2", hours_old=1, source="Reuters"),
        ],
        {},
        {},
        WEEK_START,
        {"story-x": story},
    )

    assert item.story_id == "story-x"
    assert item.title == "Jensen Huang scandal at Nvidia"
    assert item.tldr is None
    assert item.update_count == 3
    assert [u.id for u in item.period_updates] == ["u1", "u2"]
    assert [u.id for u in item.earlier_updates] == ["u0"]


def test_an_item_carries_its_storys_tldr():
    story = timeline(
        ("u0", "Resigns", 10),
        ("u1", "Senators react", 3),
        ("u2", "Returns", 0),
        tldr="Huang resigned. He has since returned.",
    )

    [item] = assemble_top_story_items(
        [ranked("u2")],
        {"u2": story_group("u2", ("u2",), "story-x")},
        {},
        {},
        [article("a2", item_id="u2", hours_old=1)],
        {},
        {},
        WEEK_START,
        {"story-x": story},
    )

    assert item.tldr == "Huang resigned. He has since returned."


def test_a_single_update_story_has_no_earlier_updates():
    [item] = assemble_top_story_items(
        [ranked("a")],
        {"a": group("a")},
        {},
        {},
        [article("e1")],
        {},
        {},
        WEEK_START,
        {"a": timeline(("a", "Update headline", 0), title=None, story_id="a")},
    )

    assert item.story_id == "a"
    assert item.title == "Update headline"
    assert item.update_count == 1
    assert [u.id for u in item.period_updates] == ["a"]
    assert item.earlier_updates == []


async def test_get_top_stories_marks_the_stories_the_reader_saved(crud):
    crud["bookmarked_story_ids"].return_value = {"small"}

    result = await get_top_stories("user-id", Period.DAY, "db", now=NOW)

    assert [(i.story_id, i.bookmarked) for i in result.items] == [
        ("big", False),
        ("small", True),
    ]
    # Once to rank (every candidate) and once for the winners' flags.
    crud["bookmarked_story_ids"].assert_awaited_with("user-id", ["big", "small"], "db")


def test_a_saved_story_gets_the_saved_story_weight():
    result = rank_top_stories(
        [cand("saved", importance=0.5), cand("other", importance=0.5)],
        Period.DAY,
        muted_tag_ids=set(),
        saved_story_ids={"saved"},
    )

    assert [(r.candidate_id, r.score) for r in result] == [
        ("saved", 2 * 0.5 + SAVED_STORY_WEIGHT),
        ("other", 2 * 0.5),
    ]


def test_saving_lifts_a_story_above_a_bigger_one():
    candidates = [cand("big", importance=0.9), cand("small", importance=0.5)]

    unsaved = rank_top_stories(candidates, Period.DAY, muted_tag_ids=set())
    saved = rank_top_stories(
        candidates, Period.DAY, muted_tag_ids=set(), saved_story_ids={"small"}
    )

    assert [r.candidate_id for r in unsaved] == ["big", "small"]
    assert [r.candidate_id for r in saved] == ["small", "big"]


def test_a_saved_story_matches_by_story_not_candidate():
    result = rank_top_stories(
        [
            cand("c-1", story_id="story-a", importance=0.1),
            cand("c-2", story_id="story-b", importance=0.5),
        ],
        Period.DAY,
        muted_tag_ids=set(),
        saved_story_ids={"story-a"},
    )

    assert [r.candidate_id for r in result] == ["c-1", "c-2"]


def test_saving_never_brings_back_a_story_the_rules_drop():
    result = rank_top_stories(
        [
            cand("one-publisher", publishers=1),
            cand("muted", tag_ids=("sport",)),
            cand("kept"),
        ],
        Period.WEEK,
        muted_tag_ids={"sport"},
        saved_story_ids={"one-publisher", "muted"},
    )

    assert [r.candidate_id for r in result] == ["kept"]


async def test_get_top_stories_ranks_a_saved_story_higher_when_personalized(crud):
    # Big scores 2 * 0.9 = 1.8; small 0.5 + 2 * 0.3 = 1.1, or 2.1 saved.
    crud["select_top_candidate_entry_affinities"].return_value = [
        affinity("small", "small-bbc", 0.5),
    ]
    crud["bookmarked_story_ids"].return_value = {"small"}

    result = await get_top_stories("user-id", Period.DAY, "db", now=NOW)

    assert [i.candidate_id for i in result.items] == ["small", "big"]


async def test_unpersonalized_ignores_saved_stories_but_still_flags_them(crud):
    crud["bookmarked_story_ids"].return_value = {"small"}

    result = await get_top_stories(
        "user-id", Period.DAY, "db", now=NOW, personalized=False
    )

    assert [(i.candidate_id, i.bookmarked) for i in result.items] == [
        ("big", False),
        ("small", True),
    ]
    # Only the flags lookup, for the winners: nothing for ranking.
    crud["bookmarked_story_ids"].assert_awaited_once()


def test_a_breaking_story_gets_the_breaking_weight():
    result = rank_top_stories(
        [cand("quake", importance=0.5), cand("other", importance=0.5)],
        Period.DAY,
        muted_tag_ids=set(),
        breaking_candidate_ids={"quake"},
    )

    assert [(r.candidate_id, r.score) for r in result] == [
        ("quake", 2 * 0.5 + BREAKING_WEIGHT),
        ("other", 2 * 0.5),
    ]


def test_breaking_lifts_a_small_story_above_a_big_one():
    candidates = [cand("big", importance=0.9), cand("quake", importance=0.2)]

    result = rank_top_stories(
        candidates, Period.DAY, muted_tag_ids=set(), breaking_candidate_ids={"quake"}
    )

    assert ids(result) == ["quake", "big"]


def test_breaking_never_brings_back_a_muted_or_thin_story():
    candidates = [
        cand("muted-quake", tag_ids=("disasters",)),
        cand("thin-quake", publishers=1),
    ]

    result = rank_top_stories(
        candidates,
        Period.WEEK,
        muted_tag_ids={"disasters"},
        breaking_candidate_ids={"muted-quake", "thin-quake"},
    )

    assert result == []


def test_breaking_candidate_ids_are_candidates_with_any_breaking_update():
    groups = {
        "story-a": group("story-a", item_ids=("u-1", "u-2")),
        "story-b": group("story-b", item_ids=("u-3",)),
    }

    assert breaking_candidate_ids(groups, {"u-2", "u-9"}) == {"story-a"}
    assert breaking_candidate_ids(groups, set()) == set()


def test_an_item_says_whether_it_is_breaking():
    groups = {"quake": group("quake"), "calm": group("calm")}

    items = assemble_top_story_items(
        [ranked("quake", 1), ranked("calm", 2)],
        groups,
        {},
        {},
        [article("quake-1", item_id="quake"), article("calm-1", item_id="calm")],
        {},
        {},
        breaking_candidate_ids={"quake"},
    )

    assert [(i.candidate_id, i.is_breaking) for i in items] == [
        ("quake", True),
        ("calm", False),
    ]


async def test_get_top_stories_lifts_and_flags_breaking_news(crud):
    # Big scores 2 * 0.9 = 1.8; small 2 * 0.3 = 0.6, or 2.6 breaking.
    crud["actively_breaking_update_ids"].return_value = {"small"}

    result = await get_top_stories("user-id", Period.DAY, "db", now=NOW)

    assert [(i.candidate_id, i.is_breaking) for i in result.items] == [
        ("small", True),
        ("big", False),
    ]
    assert crud["actively_breaking_update_ids"].await_args.args[1] == NOW


async def test_unpersonalized_skips_the_breaking_boost_but_still_flags_it(crud):
    crud["actively_breaking_update_ids"].return_value = {"small"}

    result = await get_top_stories(
        "user-id", Period.DAY, "db", now=NOW, personalized=False
    )

    assert [(i.candidate_id, i.is_breaking) for i in result.items] == [
        ("big", False),
        ("small", True),
    ]


async def test_a_reader_who_opted_out_gets_no_breaking_boost_or_flag(crud):
    crud["get_feed_settings"].return_value = FeedSettingsItem(
        hide_paywalled=False, include_breaking_news=False
    )
    crud["actively_breaking_update_ids"].return_value = {"small"}

    result = await get_top_stories("user-id", Period.DAY, "db", now=NOW)

    assert [(i.candidate_id, i.is_breaking) for i in result.items] == [
        ("big", False),
        ("small", False),
    ]
    crud["actively_breaking_update_ids"].assert_not_awaited()
