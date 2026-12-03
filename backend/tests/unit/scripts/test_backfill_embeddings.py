"""Unit tests for scripts/backfill_embeddings.py. The story services and the
database session are mocked.

The script imports `api.platform.database`, which builds `DatabaseSettings()`
at import time (see tests/unit/api/inngest/test_functions.py), so the
Postgres variables are set before that import."""

import os

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6380/0")

from contextlib import asynccontextmanager  # noqa: E402
from unittest.mock import AsyncMock, patch  # noqa: E402

from scripts import backfill_embeddings as script  # noqa: E402

_MODULE = "scripts.backfill_embeddings"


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
    def __init__(self, entry_ids, stories=None, failing=()):
        failing = set(failing)

        async def group(entry_id, db, pool):
            if entry_id in failing:
                raise RuntimeError("429")

        self.targets = {
            "SessionLocal": _fake_session,
            "attempt_entry": _attempt_once,
            "find_unembedded_entries": AsyncMock(return_value=list(entry_ids)),
            "load_candidate_pool": AsyncMock(return_value="pool"),
            "group_news_entry": AsyncMock(side_effect=group),
            "find_stories_to_assign": AsyncMock(return_value=stories or {}),
            "assign_story_updates": AsyncMock(),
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


async def test_groups_articles_in_order_with_one_shared_pool():
    with Mocks(["e1", "e2", "e3"]) as m:
        await script.backfill_embeddings()

    assert [c.args for c in m.group_news_entry.await_args_list] == [
        ("e1", "db", "pool"),
        ("e2", "db", "pool"),
        ("e3", "db", "pool"),
    ]
    m.load_candidate_pool.assert_awaited_once()


async def test_splits_only_the_stories_of_articles_that_were_grouped():
    stories = {"s2": ["e3"], "s1": ["e1"]}
    with Mocks(["e1", "e2", "e3"], stories=stories, failing={"e2"}) as m:
        await script.backfill_embeddings()

    m.find_stories_to_assign.assert_awaited_once_with(["e1", "e3"], "db")
    assert [c.args for c in m.assign_story_updates.await_args_list] == [
        ("s1", ["e1"], "db"),
        ("s2", ["e3"], "db"),
    ]


async def test_stops_after_too_many_failures_in_a_row():
    limit = script._MAX_CONSECUTIVE_FAILURES
    entry_ids = [f"e{i}" for i in range(limit + 3)]
    with Mocks(entry_ids, failing=set(entry_ids)) as m:
        await script.backfill_embeddings()

    assert m.group_news_entry.await_count == limit
    m.find_stories_to_assign.assert_not_awaited()


async def test_a_success_resets_the_failure_count():
    limit = script._MAX_CONSECUTIVE_FAILURES
    failing = [f"f{i}" for i in range(limit - 1)]
    entry_ids = [*failing, "ok", *failing, "last"]
    with Mocks(entry_ids, failing=set(failing)) as m:
        await script.backfill_embeddings()

    assert m.group_news_entry.await_count == len(entry_ids)
    m.find_stories_to_assign.assert_awaited_once_with(["ok", "last"], "db")


async def test_does_nothing_when_no_article_is_missing_an_embedding():
    with Mocks([]) as m:
        await script.backfill_embeddings()

    m.load_candidate_pool.assert_not_awaited()
    m.find_stories_to_assign.assert_not_awaited()
