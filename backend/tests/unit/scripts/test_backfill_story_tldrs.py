"""Unit tests for scripts/backfill_story_tldrs.py. The services and the
database session are mocked.

The script imports `api.platform.database`, which builds `DatabaseSettings()`
at import time (see tests/unit/api/inngest/test_functions.py), so the
Postgres variables are set before that import."""

import os

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6380/0")

from contextlib import ExitStack, asynccontextmanager  # noqa: E402
from datetime import UTC, datetime, timedelta  # noqa: E402
from unittest.mock import AsyncMock, patch  # noqa: E402

from scripts import backfill_story_tldrs as script  # noqa: E402

_MODULE = "scripts.backfill_story_tldrs"


@asynccontextmanager
async def _fake_session():
    yield "db"


async def _attempt_once(work, label) -> bool:
    try:
        await work()
        return True
    except Exception:
        return False


async def _run(story_ids, write, dry_run=False):
    mocks = {
        "SessionLocal": _fake_session,
        "attempt_entry": _attempt_once,
        "find_active_stories_needing_tldr": AsyncMock(return_value=story_ids),
        "write_story_overview": AsyncMock(side_effect=write),
        "notify_overviews_changed": AsyncMock(),
    }
    with ExitStack() as stack:
        for name, mock in mocks.items():
            stack.enter_context(patch(f"{_MODULE}.{name}", mock))
        await script.backfill_story_tldrs(dry_run=dry_run)
    return mocks


async def test_writes_tldrs_without_the_title_check_and_notifies_once():
    async def write(story_id, db, check_title):
        if story_id == "s-2":
            raise RuntimeError("claude down")
        return story_id != "s-3"

    mocks = await _run(["s-1", "s-2", "s-3", "s-4"], write)

    since = mocks["find_active_stories_needing_tldr"].await_args.args[0]
    assert abs(datetime.now(UTC) - timedelta(days=14) - since) < timedelta(minutes=1)
    calls = mocks["write_story_overview"].await_args_list
    assert sorted(call.args[0] for call in calls) == ["s-1", "s-2", "s-3", "s-4"]
    assert all(call.kwargs == {"check_title": False} for call in calls)
    # A failed story is skipped; an unchanged one isn't announced.
    mocks["notify_overviews_changed"].assert_awaited_once_with(["s-1", "s-4"])


async def test_a_dry_run_only_counts():
    mocks = await _run(["s-1"], AsyncMock(), dry_run=True)

    mocks["write_story_overview"].assert_not_awaited()
    mocks["notify_overviews_changed"].assert_not_awaited()


async def test_nothing_to_do_sends_nothing():
    mocks = await _run([], AsyncMock())

    mocks["write_story_overview"].assert_not_awaited()
    mocks["notify_overviews_changed"].assert_not_awaited()
