"""Helpers shared by the Inngest functions: running service calls in a fresh
database session (`in_session`, `run_in_session`), retrying per-entry work,
and the story overview steps both `process-ingested-entries` and
`resplit-recent-stories` end their story work with."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from itertools import batched
from typing import Any

import inngest
from api.domains.stories.service.overview import (
    notify_overviews_changed,
    write_story_overview,
)
from api.platform.database import SessionLocal

logger = logging.getLogger(__name__)

_OVERVIEWS_PER_STEP = 10
"""How many stories one `write-story-overviews-N` step handles (one Claude
call each), run `_OVERVIEW_PARALLELISM_PER_STEP` at a time."""

_OVERVIEW_PARALLELISM_PER_STEP = 5


_ATTEMPTS_PER_ENTRY = 3


async def in_session[T](
    work: Callable[..., Awaitable[T]], *args: Any, **kwargs: Any
) -> T:
    """`work(*args, db, **kwargs)` in a fresh database session: services take
    their session as the last positional argument."""
    async with SessionLocal() as db:
        return await work(*args, db, **kwargs)


async def run_in_session[T](
    ctx: inngest.Context,
    step_id: str,
    work: Callable[..., Awaitable[T]],
    *args: Any,
    **kwargs: Any,
) -> T:
    """Step `step_id`: `work(*args, db, **kwargs)` in a fresh session. The
    arguments are evaluated when this is called, before the step runs."""

    async def step() -> T:
        return await in_session(work, *args, **kwargs)

    return await ctx.step.run(step_id, step)


async def attempt_entry(work: Callable[[], Awaitable[None]], label: str) -> bool:
    """Runs `work` up to `_ATTEMPTS_PER_ENTRY` times with a short backoff.
    Returns whether it succeeded; a final failure is logged, not raised, so
    one bad entry never re-runs the rest of its step."""
    for attempt in range(1, _ATTEMPTS_PER_ENTRY + 1):
        try:
            await work()
            return True
        except Exception:
            if attempt == _ATTEMPTS_PER_ENTRY:
                logger.exception("Giving up on %s after %d attempts", label, attempt)
                return False
            await asyncio.sleep(2**attempt)
    return False


def raise_if_all_failed(succeeded: Sequence[bool], action: str) -> None:
    """When every entry in a step failed, the cause is likely shared (the
    database, Voyage AI or Claude being down), so let Inngest retry the
    whole step later instead of moving on."""
    if succeeded and not any(succeeded):
        raise RuntimeError(f"Every entry in this step failed to {action}")


async def write_story_overviews(ctx: inngest.Context, story_ids: list[str]) -> None:
    """Writes the overview of each story in `story_ids`, in chunked
    `write-story-overviews-N` steps, then, if any TLDR or title changed, one
    `notify-top-stories` step tells open Top stories to refetch. Never fails
    the run: a story whose call keeps failing still needs an overview, so a
    later run retries it."""
    changed: list[str] = []

    for index, chunk in enumerate(batched(story_ids, _OVERVIEWS_PER_STEP)):

        async def write_chunk(chunk: tuple[str, ...] = chunk) -> list[str]:
            semaphore = asyncio.Semaphore(_OVERVIEW_PARALLELISM_PER_STEP)
            chunk_changed: list[str] = []

            async def write_one(story_id: str) -> None:
                if await in_session(write_story_overview, story_id):
                    chunk_changed.append(story_id)

            async def bounded(story_id: str) -> bool:
                async with semaphore:
                    return await attempt_entry(
                        lambda: write_one(story_id),
                        f"write the overview of story {story_id}",
                    )

            await asyncio.gather(*(bounded(story_id) for story_id in chunk))
            return sorted(chunk_changed)

        changed += await ctx.step.run(f"write-story-overviews-{index}", write_chunk)

    if changed:

        async def notify() -> None:
            await notify_overviews_changed(changed)

        await ctx.step.run("notify-top-stories", notify)
