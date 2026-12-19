"""Unit tests for story matching (api/domains/stories/service/grouping.py). All data
access
and the Voyage/Anthropic calls are mocked -- exercising them for real means
calling live external APIs, which unit tests must never do.
"""

import re
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from api.domains.stories.rules.match_rules import MatchDecision
from api.domains.stories.service.grouping import (
    CandidatePool,
    _embedding_text,
    find_unembedded_entries,
    group_news_entry,
    load_candidate_pool,
)
from api.domains.stories.types import (
    LatestStoryUpdateItem,
    MatchCandidateItem,
    MatchedStoryItem,
    NewsEntryGroupingInfo,
    PoolEntryItem,
)
from infrastructure.models.news import ClassificationStatus
from tests.fakes import FakeEmbeddingClient, use_embedding_client

_DB = "db-session"


def make_info(
    tag_id="tag-1",
    status=ClassificationStatus.CLASSIFIED,
    title="Huang resigns as Nvidia CEO",
    summary=None,
) -> NewsEntryGroupingInfo:
    return NewsEntryGroupingInfo(
        id="entry-1",
        title=title,
        summary=summary,
        ingested_at=datetime(2026, 11, 20, tzinfo=UTC),
        classification_status=status,
        tag_id=tag_id,
    )


def story(id_, day, article_count, matched) -> MatchedStoryItem:
    return MatchedStoryItem(
        id=id_,
        created_at=datetime(2026, 11, day, tzinfo=UTC),
        article_count=article_count,
        matched_entry_ids=matched,
    )


def candidates_of(story_ids, _updates_per_story, _db) -> list[MatchCandidateItem]:
    return [
        MatchCandidateItem(story_id=s, title=f"Title {s}", update_headlines=["U"])
        for s in story_ids
    ]


def confirm_all(prompt: str) -> MatchDecision:
    """The "same story?" answer that confirms every candidate in `prompt`."""
    return MatchDecision(stories=re.findall(r"^(S\d+):", prompt, re.MULTILINE))


class Mocks:
    """Patches every collaborator of `group_news_entry`; attributes are the
    mocks, by the name they're patched under. By default Claude confirms
    every candidate story."""

    def __init__(self, info, stories=(), latest=None, titles=("A", "B")):
        latest = latest or LatestStoryUpdateItem(
            id="update-latest", headline=None, article_count=1
        )
        self.targets = {
            "select_news_entry_grouping_info": AsyncMock(return_value=info),
            "upsert_standalone_story_update": AsyncMock(),
            "set_news_entry_embedding": AsyncMock(),
            "select_stories_of_entries": AsyncMock(return_value=list(stories)),
            "select_match_candidates": AsyncMock(side_effect=candidates_of),
            "decide_story_match": AsyncMock(side_effect=confirm_all),
            "merge_stories": AsyncMock(),
            "select_latest_story_update": AsyncMock(return_value=latest),
            "add_entries_to_story_update": AsyncMock(),
            "select_story_update_article_titles": AsyncMock(return_value=list(titles)),
            "generate_group_title": AsyncMock(return_value="Huang scandal"),
            "update_story_update_headline": AsyncMock(),
            "select_grouping_pool": AsyncMock(return_value=[]),
            "select_unembedded_entry_ids": AsyncMock(return_value=[]),
        }
        self._patches = [
            patch(f"api.domains.stories.service.grouping.{name}", mock)
            for name, mock in self.targets.items()
        ]
        self.embedder = FakeEmbeddingClient([1.0, 0.0])
        self.targets["embed"] = self.embedder.embed
        self._embedder_swap = use_embedding_client(self.embedder)

    def __getattr__(self, name):
        return self.targets[name]

    def __enter__(self):
        for p in self._patches:
            p.start()
        self._embedder_swap.__enter__()
        return self

    def __exit__(self, *exc):
        self._embedder_swap.__exit__(*exc)
        for p in self._patches:
            p.stop()


def pool_with(*entries) -> CandidatePool:
    return CandidatePool(list(entries))


async def test_ignores_unknown_entries():
    with Mocks(None) as m:
        await group_news_entry("entry-1", _DB, pool_with())

    m.upsert_standalone_story_update.assert_not_awaited()


async def test_skips_entries_that_are_not_classified():
    with Mocks(make_info(status=ClassificationStatus.UNCATEGORIZED)) as m:
        await group_news_entry("entry-1", _DB, pool_with())

    m.upsert_standalone_story_update.assert_not_awaited()
    m.embed.assert_not_awaited()


async def test_skips_entries_without_a_tag():
    with Mocks(make_info(tag_id=None)) as m:
        await group_news_entry("entry-1", _DB, pool_with())

    m.upsert_standalone_story_update.assert_not_awaited()
    m.embed.assert_not_awaited()


async def test_without_a_match_the_entry_stays_a_story_of_its_own():
    pool = pool_with(("other", [0.0, 1.0]))
    with Mocks(make_info()) as m:
        await group_news_entry("entry-1", _DB, pool)

    m.upsert_standalone_story_update.assert_awaited_once_with("entry-1", "tag-1", _DB)
    m.set_news_entry_embedding.assert_awaited_once_with("entry-1", [1.0, 0.0], _DB)
    m.select_stories_of_entries.assert_not_awaited()
    m.add_entries_to_story_update.assert_not_awaited()
    # The entry is now a candidate for the rest of the step.
    assert pool.matches([1.0, 0.0], "someone-else") == ["entry-1"]


async def test_matching_lone_articles_joins_the_oldest_ones_update():
    stories = [story("story-new", 19, 1, ["c2"]), story("story-old", 18, 1, ["c1"])]
    pool = pool_with(("c1", [1.0, 0.0]), ("c2", [1.0, 0.0]))
    with Mocks(make_info(), stories=stories) as m:
        await group_news_entry("entry-1", _DB, pool)

    m.select_stories_of_entries.assert_awaited_once_with(["c1", "c2"], _DB)
    m.merge_stories.assert_awaited_once_with("story-old", [], _DB)
    m.select_latest_story_update.assert_awaited_once_with("story-old", _DB)
    m.add_entries_to_story_update.assert_awaited_once_with(
        "update-latest", ["entry-1", "c2"], _DB
    )
    m.generate_group_title.assert_awaited_once_with(["A", "B"])
    m.update_story_update_headline.assert_awaited_once_with(
        "update-latest", "Huang scandal", _DB
    )


async def test_joining_a_story_matches_across_tags_and_keeps_its_headline():
    stories = [story("story-a", 10, 5, ["c1"])]
    latest = LatestStoryUpdateItem(id="update-a", headline="Existing", article_count=5)
    pool = pool_with(("c1", [1.0, 0.0]))
    with Mocks(make_info(tag_id="politics"), stories=stories, latest=latest) as m:
        await group_news_entry("entry-1", _DB, pool)

    m.add_entries_to_story_update.assert_awaited_once_with("update-a", ["entry-1"], _DB)
    m.generate_group_title.assert_not_awaited()
    m.update_story_update_headline.assert_not_awaited()


async def test_bridging_stories_merges_into_the_oldest_with_several_articles():
    stories = [
        story("story-lone-oldest", 1, 1, ["c3"]),
        story("story-b", 12, 3, ["c2"]),
        story("story-a", 10, 4, ["c1"]),
    ]
    latest = LatestStoryUpdateItem(id="update-a", headline="Existing", article_count=4)
    pool = pool_with(("c1", [1.0, 0.0]), ("c2", [1.0, 0.0]), ("c3", [1.0, 0.0]))
    with Mocks(make_info(), stories=stories, latest=latest) as m:
        await group_news_entry("entry-1", _DB, pool)

    m.merge_stories.assert_awaited_once_with("story-a", ["story-b"], _DB)
    m.add_entries_to_story_update.assert_awaited_once_with(
        "update-a", ["entry-1", "c3"], _DB
    )


async def test_loads_its_own_pool_when_none_is_given():
    with Mocks(make_info()) as m:
        m.select_grouping_pool.return_value = [
            PoolEntryItem(id="c1", embedding=[0.0, 1.0])
        ]
        await group_news_entry("entry-1", _DB)

    m.select_grouping_pool.assert_awaited_once()
    m.select_stories_of_entries.assert_not_awaited()


async def test_load_candidate_pool_reads_the_activity_window():
    with Mocks(make_info()) as m:
        m.select_grouping_pool.return_value = [
            PoolEntryItem(id="c1", embedding=[1.0, 0.0])
        ]
        pool = await load_candidate_pool(_DB)

    since = m.select_grouping_pool.await_args.args[0]
    assert round((datetime.now(UTC) - since).total_seconds() / 86400) == 14
    assert pool.matches([1.0, 0.0], "x") == ["c1"]


async def test_find_unembedded_entries_reads_the_activity_window():
    with Mocks(make_info()) as m:
        m.select_unembedded_entry_ids.return_value = ["e1", "e2"]
        entry_ids = await find_unembedded_entries(_DB)

    since = m.select_unembedded_entry_ids.await_args.args[0]
    assert round((datetime.now(UTC) - since).total_seconds() / 86400) == 14
    assert entry_ids == ["e1", "e2"]


def test_pool_matches_at_or_above_the_threshold_and_excludes_the_entry():
    pool = pool_with(
        ("same", [1.0, 0.0]),
        ("close", [0.9, 0.3]),  # cosine ~0.949
        ("far", [0.5, 0.866]),  # cosine 0.5
        ("self", [1.0, 0.0]),
    )

    assert pool.matches([2.0, 0.0], "self") == ["same", "close"]


def test_pool_ignores_zero_vectors_and_replaces_re_added_entries():
    pool = pool_with(("zero", [0.0, 0.0]), ("moved", [0.0, 1.0]))
    pool.add("moved", [1.0, 0.0])

    assert pool.matches([1.0, 0.0], "x") == ["moved"]
    assert pool.matches([0.0, 0.0], "x") == []


def test_an_empty_pool_matches_nothing():
    assert pool_with().matches([1.0, 0.0], "x") == []


def test_embedding_text_is_the_headline_and_the_summary():
    text = _embedding_text("A headline", "The feed's short summary.")

    assert text == "A headline\nThe feed's short summary."


def test_embedding_text_is_the_headline_alone_without_a_summary():
    assert _embedding_text("A headline", None) == "A headline"


async def test_group_news_entry_embeds_the_headline_and_summary():
    info = make_info(title="F-16 goes down", summary="The pilot was rescued.")
    with Mocks(info) as m:
        await group_news_entry("entry-1", _DB, pool_with())

    m.embed.assert_awaited_once_with("F-16 goes down\nThe pilot was rescued.")


async def test_a_rejected_match_leaves_the_entry_a_story_of_its_own():
    stories = [story("story-a", 10, 5, ["c1"])]
    pool = pool_with(("c1", [1.0, 0.0]))
    with Mocks(make_info(summary="The pilot was rescued."), stories=stories) as m:
        m.decide_story_match.side_effect = None
        m.decide_story_match.return_value = MatchDecision(stories=[])
        await group_news_entry("entry-1", _DB, pool)

    prompt = m.decide_story_match.await_args.args[0]
    assert "Huang resigns as Nvidia CEO" in prompt
    assert "The pilot was rescued." in prompt
    assert "S1: Title story-a" in prompt
    m.merge_stories.assert_not_awaited()
    m.add_entries_to_story_update.assert_not_awaited()


async def test_only_confirmed_stories_are_joined_and_merged():
    # The entry matches both stories, but Claude confirms only story-b, so
    # story-a is neither joined nor merged.
    stories = [story("story-a", 10, 4, ["c1"]), story("story-b", 12, 3, ["c2"])]
    latest = LatestStoryUpdateItem(id="update-b", headline="Existing", article_count=3)
    pool = pool_with(("c1", [1.0, 0.0]), ("c2", [1.0, 0.0]))
    with Mocks(make_info(), stories=stories, latest=latest) as m:
        m.decide_story_match.side_effect = None
        m.decide_story_match.return_value = MatchDecision(stories=["S2"])
        await group_news_entry("entry-1", _DB, pool)

    m.select_match_candidates.assert_awaited_once_with(["story-a", "story-b"], 3, _DB)
    m.merge_stories.assert_awaited_once_with("story-b", [], _DB)
    m.select_latest_story_update.assert_awaited_once_with("story-b", _DB)
    m.add_entries_to_story_update.assert_awaited_once_with("update-b", ["entry-1"], _DB)


async def test_candidates_are_ranked_by_their_best_matched_article():
    stories = [story("story-far", 1, 3, ["far"]), story("story-near", 9, 3, ["near"])]
    pool = pool_with(("far", [0.9, 0.3]), ("near", [1.0, 0.0]))
    with Mocks(make_info(), stories=stories) as m:
        await group_news_entry("entry-1", _DB, pool)

    m.select_match_candidates.assert_awaited_once_with(
        ["story-near", "story-far"], 3, _DB
    )


async def test_vanished_candidates_skip_the_call():
    stories = [story("story-a", 10, 5, ["c1"])]
    with Mocks(make_info(), stories=stories) as m:
        m.select_match_candidates.side_effect = None
        m.select_match_candidates.return_value = []
        await group_news_entry("entry-1", _DB, pool_with(("c1", [1.0, 0.0])))

    m.decide_story_match.assert_not_awaited()
    m.add_entries_to_story_update.assert_not_awaited()


async def test_a_failed_call_raises_so_the_step_retries_the_entry():
    stories = [story("story-a", 10, 5, ["c1"])]
    with Mocks(make_info(), stories=stories) as m:
        m.decide_story_match.side_effect = RuntimeError("Claude is down")
        with pytest.raises(RuntimeError):
            await group_news_entry("entry-1", _DB, pool_with(("c1", [1.0, 0.0])))

    m.upsert_standalone_story_update.assert_awaited_once()
    m.add_entries_to_story_update.assert_not_awaited()


def test_pool_scores_are_the_cosine_similarities_of_the_matches():
    pool = pool_with(("same", [1.0, 0.0]), ("far", [0.0, 1.0]))

    assert pool.scores([3.0, 0.0], "x") == {"same": pytest.approx(1.0)}
