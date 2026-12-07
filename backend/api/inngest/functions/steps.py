"""Retry helpers shared by the Inngest functions' per-entry steps, and the
story overview steps both `process-ingested-entries` and
`resplit-recent-stories` end their story work with."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from itertools import batched

import inngest
from api.domains.stories.service.overview import write_story_overview
from api.platform.database import SessionLocal

logger = logging.getLogger(__name__)

_OVERVIEWS_PER_STEP = 10
"""How many stories one `write-story-overviews-N` step handles (one Claude
call each), run `_OVERVIEW_PARALLELISM_PER_STEP` at a time."""

_OVERVIEW_PARALLELISM_PER_STEP = 5


_ATTEMPTS_PER_ENTRY = 3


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
    `write-story-overviews-N` steps. Never fails the run: a story whose call
    keeps failing still needs an overview, so a later run retries it."""

    async def write_one(story_id: str) -> None:
        async with SessionLocal() as db:
            await write_story_overview(story_id, db)

    for index, chunk in enumerate(batched(story_ids, _OVERVIEWS_PER_STEP)):

        async def write_chunk(chunk: tuple[str, ...] = chunk) -> None:
            semaphore = asyncio.Semaphore(_OVERVIEW_PARALLELISM_PER_STEP)

            async def bounded(story_id: str) -> bool:
                async with semaphore:
                    return await attempt_entry(
                        lambda: write_one(story_id),
                        f"write the overview of story {story_id}",
                    )

            await asyncio.gather(*(bounded(story_id) for story_id in chunk))

        await ctx.step.run(f"write-story-overviews-{index}", write_chunk)
