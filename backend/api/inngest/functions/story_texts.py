"""`generate_story_texts`: writes headlines and summaries for the requested
updates (`stories/texts.requested`, `api.domains.stories`), in chunks, then
tells open Top stories and story pages over SSE (`top_stories.updated`,
`story.updated`). Idempotent on the event key, one run at a time."""

from itertools import batched

import inngest
from api.domains.stories.service.texts import (
    STORIES_SELECTED_EVENT,
    notify_story_texts_ready,
    write_story_texts,
)
from api.platform.database import SessionLocal
from api.platform.inngest_client import get_inngest_client

_STORY_TEXTS_PER_STEP = 10


@get_inngest_client().create_function(
    fn_id="generate-story-texts",
    trigger=inngest.TriggerEvent(event=STORIES_SELECTED_EVENT),
    # The key is the sorted ids plus the UTC hour
    # (api.domains.stories.story_texts_event), so the same set is
    # handled at most once an hour.
    idempotency="event.data.key",
    # One run at a time, so two overlapping requests never write the same
    # story twice: `write_story_texts` re-checks each story first.
    concurrency=[inngest.Concurrency(limit=1)],
)
async def generate_story_texts(ctx: inngest.Context) -> None:
    item_ids = ctx.event.data["item_ids"]
    ready: list[str] = []
    for index, chunk in enumerate(batched(item_ids, _STORY_TEXTS_PER_STEP)):

        async def write(chunk: tuple[str, ...] = chunk) -> list[str]:
            async with SessionLocal() as db:
                return await write_story_texts(list(chunk), db)

        ready += await ctx.step.run(f"write-chunk-{index}", write)

    if not ready:
        return

    # Its own step, so a retried publish never writes texts again.
    async def notify() -> None:
        async with SessionLocal() as db:
            await notify_story_texts_ready(ready, db)

    await ctx.step.run("notify-readers", notify)
