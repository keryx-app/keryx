"""Unit tests for re-embedding and re-matching stored articles
(api/domains/stories/service/rematch.py). Data access and the Voyage and
Claude calls are mocked."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from api.domains.stories.service.grouping import CandidatePool
from api.domains.stories.service.rematch import (
    find_story_entries,
    reembed_news_entries,
    rematch_news_entry,
)
from api.domains.stories.types import (
    EmbeddingTextItem,
    LatestStoryUpdateItem,
    MatchedStoryItem,
)
from tests.fakes import FakeEmbeddingClient, use_embedding_client

_DB = "db-session"
_REMATCH = "api.domains.stories.service.rematch"
_GROUPING = "api.domains.stories.service.grouping"


def story(id_, day, article_count, matched) -> MatchedStoryItem:
    return MatchedStoryItem(
        id=id_,
        created_at=datetime(2026, 11, day, tzinfo=UTC),
        article_count=article_count,
        matched_entry_ids=matched,
    )


class Mocks:
    """Patches the collaborators of the re-match functions, including the
    ones `join_matched_stories` (grouping) uses."""

    def __init__(self, stories=(), latest=None):
        latest = latest or LatestStoryUpdateItem(
            id="update-latest", headline="Existing", article_count=3
        )
        self.targets = {
            f"{_REMATCH}.select_stories_of_entries": AsyncMock(
                return_value=list(stories)
            ),
            f"{_REMATCH}.select_story_entry_ids": AsyncMock(return_value=[]),
            f"{_REMATCH}.select_embedding_texts": AsyncMock(return_value=[]),
            f"{_REMATCH}.set_news_entry_embeddings": AsyncMock(),
            f"{_GROUPING}.merge_stories": AsyncMock(),
            f"{_GROUPING}.select_latest_story_update": AsyncMock(return_value=latest),
            f"{_GROUPING}.add_entries_to_story_update": AsyncMock(),
            f"{_GROUPING}.select_story_update_article_titles": AsyncMock(
                return_value=["A", "B"]
            ),
            f"{_GROUPING}.generate_group_title": AsyncMock(return_value="Title"),
            f"{_GROUPING}.update_story_update_headline": AsyncMock(),
        }
        self._patches = [patch(name, mock) for name, mock in self.targets.items()]
        self.embedder = FakeEmbeddingClient()
        self.targets["embedder.embed_many"] = self.embedder.embed_many
        self._embedder_swap = use_embedding_client(self.embedder)

    def __getattr__(self, name):
        for target, mock in self.targets.items():
            if target.endswith(f".{name}"):
                return mock
        raise AttributeError(name)

    def __enter__(self):
        for p in self._patches:
            p.start()
        self._embedder_swap.__enter__()
        return self

    def __exit__(self, *exc):
        self._embedder_swap.__exit__(*exc)
        for p in self._patches:
            p.stop()


def pool_of(*entry_ids, far=()) -> CandidatePool:
    """`entry_ids` all share one embedding, so they match each other; the
    ids in `far` match nothing."""
    entries = [(entry_id, [1.0, 0.0]) for entry_id in entry_ids]
    entries += [(entry_id, [0.0, 1.0]) for entry_id in far]
    return CandidatePool(entries)


async def test_an_article_without_matches_stays_where_it_is():
    with Mocks() as m:
        moved = await rematch_news_entry("e1", _DB, pool_of("e1", far=["x"]))

    assert moved == []
    m.select_stories_of_entries.assert_not_awaited()
    m.merge_stories.assert_not_awaited()


async def test_matches_already_in_the_articles_story_change_nothing():
    stories = [story("s1", 1, 3, ["e1", "e2"])]
    with Mocks(stories=stories) as m:
        moved = await rematch_news_entry("e1", _DB, pool_of("e1", "e2"))

    assert moved == []
    m.select_stories_of_entries.assert_awaited_once_with(["e1", "e2"], _DB)
    m.merge_stories.assert_not_awaited()
    m.add_entries_to_story_update.assert_not_awaited()


async def test_a_story_split_off_is_merged_with_its_updates_and_nothing_moves():
    stories = [story("s-new", 5, 2, ["e2"]), story("s-old", 1, 4, ["e1"])]
    with Mocks(stories=stories) as m:
        moved = await rematch_news_entry("e1", _DB, pool_of("e1", "e2"))

    assert moved == []
    m.merge_stories.assert_awaited_once_with("s-old", ["s-new"], _DB)
    m.add_entries_to_story_update.assert_not_awaited()


async def test_the_article_of_a_lone_story_joins_the_target_latest_update():
    stories = [story("s-multi", 1, 4, ["e1"]), story("s-lone", 5, 1, ["e2"])]
    with Mocks(stories=stories) as m:
        moved = await rematch_news_entry("e1", _DB, pool_of("e1", "e2"))

    assert moved == ["e2"]
    m.merge_stories.assert_awaited_once_with("s-multi", [], _DB)
    m.add_entries_to_story_update.assert_awaited_once_with("update-latest", ["e2"], _DB)


async def test_a_lone_article_joins_the_story_it_matches():
    stories = [story("s-lone", 5, 1, ["e1"]), story("s-multi", 1, 4, ["e2"])]
    with Mocks(stories=stories) as m:
        moved = await rematch_news_entry("e1", _DB, pool_of("e1", "e2"))

    assert moved == ["e1"]
    m.add_entries_to_story_update.assert_awaited_once_with("update-latest", ["e1"], _DB)


async def test_two_lone_articles_join_the_oldest_and_get_a_headline():
    stories = [story("s-new", 5, 1, ["e1"]), story("s-old", 1, 1, ["e2"])]
    latest = LatestStoryUpdateItem(id="update-old", headline=None, article_count=1)
    with Mocks(stories=stories, latest=latest) as m:
        moved = await rematch_news_entry("e1", _DB, pool_of("e1", "e2"))

    assert moved == ["e1"]
    m.add_entries_to_story_update.assert_awaited_once_with("update-old", ["e1"], _DB)
    m.update_story_update_headline.assert_awaited_once_with("update-old", "Title", _DB)


async def test_find_story_entries_reads_the_activity_window():
    with Mocks() as m:
        m.select_story_entry_ids.return_value = ["e1", "e2"]
        entry_ids = await find_story_entries(_DB)

    since = m.select_story_entry_ids.await_args.args[0]
    assert round((datetime.now(UTC) - since).total_seconds() / 86400) == 14
    assert entry_ids == ["e1", "e2"]


async def test_reembed_embeds_headline_and_summary_in_one_call():
    texts = [
        EmbeddingTextItem(id="e1", title="Jet down", summary="Pilot safe."),
        EmbeddingTextItem(id="e2", title="Tanker hit", summary=None),
    ]
    with Mocks() as m:
        m.select_embedding_texts.return_value = texts
        m.embed_many.return_value = [[1.0, 0.0], [0.0, 1.0]]
        await reembed_news_entries(["e1", "e2"], _DB)

    m.select_embedding_texts.assert_awaited_once_with(["e1", "e2"], _DB)
    m.embed_many.assert_awaited_once_with(["Jet down\nPilot safe.", "Tanker hit"])
    m.set_news_entry_embeddings.assert_awaited_once_with(
        {"e1": [1.0, 0.0], "e2": [0.0, 1.0]}, _DB
    )


async def test_reembed_of_nothing_calls_nothing():
    with Mocks() as m:
        await reembed_news_entries([], _DB)

    m.embed_many.assert_not_awaited()
    m.set_news_entry_embeddings.assert_not_awaited()


def test_pool_matches_of_an_article_in_the_pool():
    pool = pool_of("e1", "e2", far=["x"])

    assert pool.matches_of("e1") == ["e2"]
    assert pool.matches_of("unknown") == []
