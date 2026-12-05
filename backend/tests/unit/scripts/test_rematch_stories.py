"""Unit tests for scripts/rematch_stories.py. The services and the database
session are mocked.

The script imports `api.platform.database`, which builds `DatabaseSettings()`
at import time (see tests/unit/api/inngest/test_functions.py), so the
Postgres variables are set before that import."""

import os

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6380/0")

from contextlib import asynccontextmanager  # noqa: E402
from unittest.mock import AsyncMock, patch  # noqa: E402

from scripts import rematch_stories as script  # noqa: E402

_MODULE = "scripts.rematch_stories"


@asynccontextmanager
async def _fake_session():
    yield "db"


async def _attempt_once(work, label) -> bool:
    try:
        await work()
        return True
    except Exception:
        return False


class Mocks:
    def __init__(self, entry_ids, moved=None, failing_batches=()):
        moved = moved or {}
        failing = set(failing_batches)
        self.calls: list[str] = []

        async def reembed(batch, db):
            self.calls.append("reembed")
            if tuple(batch) in failing:
                raise RuntimeError("429")

        async def load_pool(db):
            self.calls.append("load_pool")
            return "pool"

        async def rematch(entry_id, db, pool):
            return moved.get(entry_id, [])

        self.targets = {
            "SessionLocal": _fake_session,
            "attempt_entry": _attempt_once,
            "_BATCH_SIZE": 2,
            "refresh_news_entry_summaries": AsyncMock(return_value=3),
            "find_story_entries": AsyncMock(return_value=list(entry_ids)),
            "reembed_news_entries": AsyncMock(side_effect=reembed),
            "load_candidate_pool": AsyncMock(side_effect=load_pool),
            "rematch_news_entry": AsyncMock(side_effect=rematch),
            "_assign_updates": AsyncMock(return_value=0),
        }
        self._patches = [
            patch(f"{_MODULE}.{name}", target) for name, target in self.targets.items()
        ]

    def __getattr__(self, name):
        return self.targets[name]

    def __enter__(self):
        for p in self._patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in self._patches:
            p.stop()


async def test_refreshes_summaries_then_reembeds_in_batches_before_rematching():
    with Mocks(["e1", "e2", "e3"]) as m:
        await script.rematch_stories(dry_run=False)

    m.refresh_news_entry_summaries.assert_awaited_once_with("db")
    assert [c.args[0] for c in m.reembed_news_entries.await_args_list] == [
        ["e1", "e2"],
        ["e3"],
    ]
    # The pool is read once, after every article has its new embedding.
    assert m.calls == ["reembed", "reembed", "load_pool"]
    assert [c.args for c in m.rematch_news_entry.await_args_list] == [
        ("e1", "db", "pool"),
        ("e2", "db", "pool"),
        ("e3", "db", "pool"),
    ]


async def test_splits_only_the_stories_articles_moved_into():
    with Mocks(["e1", "e2", "e3"], moved={"e1": ["e2"], "e3": ["e3"]}) as m:
        await script.rematch_stories(dry_run=False)

    m._assign_updates.assert_awaited_once_with(["e2", "e3"])


async def test_nothing_to_split_when_no_article_moved():
    with Mocks(["e1"]) as m:
        await script.rematch_stories(dry_run=False)

    m._assign_updates.assert_not_awaited()


async def test_stops_before_rematching_when_voyage_keeps_failing():
    batches = [("e1", "e2"), ("e3", "e4"), ("e5", "e6")]
    entry_ids = [entry for batch in batches for entry in batch]
    with (
        Mocks(entry_ids, failing_batches=batches) as m,
        patch(f"{_MODULE}._MAX_CONSECUTIVE_FAILURES", 2),
    ):
        await script.rematch_stories(dry_run=False)

    assert m.reembed_news_entries.await_count == 2
    m.load_candidate_pool.assert_not_awaited()
    m.rematch_news_entry.assert_not_awaited()


async def test_a_failed_batch_alone_does_not_stop_the_run():
    with Mocks(["e1", "e2", "e3"], failing_batches=[("e1", "e2")]) as m:
        await script.rematch_stories(dry_run=False)

    assert m.reembed_news_entries.await_count == 2
    assert m.rematch_news_entry.await_count == 3


async def test_a_dry_run_only_counts():
    with Mocks(["e1", "e2", "e3"]) as m:
        await script.rematch_stories(dry_run=True)

    m.find_story_entries.assert_awaited_once()
    m.refresh_news_entry_summaries.assert_not_awaited()
    m.reembed_news_entries.assert_not_awaited()
    m.rematch_news_entry.assert_not_awaited()


async def test_does_nothing_when_there_are_no_articles():
    with Mocks([]) as m:
        await script.rematch_stories(dry_run=False)

    m.reembed_news_entries.assert_not_awaited()
    m.load_candidate_pool.assert_not_awaited()
