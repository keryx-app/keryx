"""`resplit_recent_stories` (KER-223): replays update assignment over recent
single-update stories on `stories/resplit.requested`, a few stories per step,
one run at a time, then writes the overview of the stories it re-split
(KER-282) once, at the end, rather than once per replayed day."""

import logging
from datetime import UTC, datetime
from itertools import batched

import inngest
from api.domains.stories.service.overview import stories_needing_overview
from api.domains.stories.service.resplit import (
    RESPLIT_EVENT,
    find_stories_to_resplit,
    resplit_story,
)
from api.inngest.functions.steps import attempt_entry, write_story_overviews
from api.platform.database import SessionLocal
from api.platform.inngest_client import get_inngest_client

logger = logging.getLogger(__name__)


_RESPLIT_STORIES_PER_STEP = 5


@get_inngest_client().create_function(
    fn_id="resplit-recent-stories",
    trigger=inngest.TriggerEvent(event=RESPLIT_EVENT),
    # One backfill at a time; a second request while one runs waits.
    concurrency=[inngest.Concurrency(limit=1)],
)
async def resplit_recent_stories(ctx: inngest.Context) -> dict[str, int]:
    """The KER-223 backfill: replays the update assignment over every recent
    story still held in a single update (`api.domains.stories.service.resplit`)."""

    async def find() -> list[str]:
        async with SessionLocal() as db:
            return await find_stories_to_resplit(datetime.now(UTC), db)

    story_ids = await ctx.step.run("find-stories-to-resplit", find)

    async def resplit_one(story_id: str, created: list[int]) -> None:
        async with SessionLocal() as db:
            created.append(await resplit_story(story_id, db))

    updates_created = 0
    for index, chunk in enumerate(batched(story_ids, _RESPLIT_STORIES_PER_STEP)):

        async def resplit_chunk(chunk: tuple[str, ...] = chunk) -> int:
            created: list[int] = []
            for story_id in chunk:
                await attempt_entry(
                    lambda story_id=story_id: resplit_one(story_id, created),
                    f"re-split story {story_id}",
                )
            return sum(created)

        updates_created += await ctx.step.run(f"resplit-chunk-{index}", resplit_chunk)

    async def find_overviews() -> list[str]:
        async with SessionLocal() as db:
            return await stories_needing_overview(story_ids, db)

    await write_story_overviews(
        ctx, await ctx.step.run("find-stories-needing-overview", find_overviews)
    )

    logger.info(
        "Re-split %d stories, creating %d updates", len(story_ids), updates_created
    )
    return {"stories": len(story_ids), "updates_created": updates_created}
