"""`process_ingested_entries`: the whole pipeline for one ingestion batch
(`news/entries.ingested`) in a single run, so an ingest costs one run instead
of four event-chained ones. It fetches and parses each entry's article page,
classifies using the extracted content plus the title, matches each entry to
a story via embedding similarity, splits the stories it touched into updates
by development (one Claude call per story), writes the TLDR of the stories
whose update count changed (KER-282), flags recent updates that are
breaking news (batched Claude calls, KER-261), recomputes the shared Top stories
candidate sets, then rebuilds the feed cache of every user who logged in
within the last 14 days, and asks once for headline and summary text for the
updates in every active reader's Top stories (`stories/texts.requested`,
KER-236).

Extraction and grouping run `_ENTRIES_PER_STEP` entries per step, each entry
retried on its own inside the step (`steps.attempt_entry`), so a single
blocked site or failed embedding never affects the rest of the batch.

Kept intentionally thin: the logic lives in the domains
(`api.domains.news.service.extraction`, `...news.service.tagging`,
`...stories.service.grouping`, `...stories.service.updates`,
`...stories.service.overview`, `...stories.service.breaking`,
`...ranking.service.top_stories`), which is what gets unit tested. The tests
in `backend/tests/unit/api/inngest/` only check how steps are wired together."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from itertools import batched

import inngest
from api.domains.news.service.entries import get_news_entries
from api.domains.news.service.extraction import extract_content_for_entry
from api.domains.news.service.tagging.pipeline import classify_and_tag_news_entries
from api.domains.ranking.service.feed import refresh_feed_cache_for_user
from api.domains.ranking.service.story_texts import request_story_texts
from api.domains.ranking.service.top_stories import compute_top_story_candidates
from api.domains.stories.service.breaking import flag_breaking_updates
from api.domains.stories.service.grouping import (
    CandidatePool,
    group_news_entry,
    load_candidate_pool,
)
from api.domains.stories.service.overview import find_stories_needing_overview
from api.domains.stories.service.updates import (
    assign_story_updates,
    find_stories_to_assign,
)
from api.domains.users.service.users import list_active_user_ids
from api.inngest.functions.steps import (
    attempt_entry,
    raise_if_all_failed,
    write_story_overviews,
)
from api.platform.database import SessionLocal
from api.platform.inngest_client import get_inngest_client

logger = logging.getLogger(__name__)

_INGESTION_CONCURRENCY_LIMIT = 5
"""Caps how many ingestion batches are processed at once, so a backlog
doesn't fire dozens of concurrent requests at external sites, Voyage AI or
Claude."""

_INGESTION_RETRIES = 2
"""Retries per step. Single-entry failures are retried inside the step (see
`attempt_entry`), so these mostly cover shared outages: the database, the
tagging LLM call, or every entry in a step failing at once."""

"""Retries per step. Mostly for Resend errors on `send`; a failed summary
never raises (it marks the delivery failed), so the LLM isn't retried."""

"""Caps how many newsletters are written and sent at once, so a busy hour
doesn't flood the LLM or Resend with parallel requests."""

_ENTRIES_PER_STEP = 10
"""How many entries one extraction or grouping step handles. Inngest bills
every step, so one step per entry made these two loops most of the monthly
execution count. Batching trades per-entry step retries for the in-process
attempts in `attempt_entry`."""

"""In-step attempts per entry before it's logged and skipped, standing in
for the per-entry Inngest retries a single-entry step used to get."""

_EXTRACTION_PARALLELISM_PER_STEP = 5

_STORIES_PER_STEP = 10
"""How many stories one update-assignment step handles (one Claude call
each), run `_ASSIGNMENT_PARALLELISM_PER_STEP` at a time."""

_ASSIGNMENT_PARALLELISM_PER_STEP = 5

"""How many stories one re-split backfill step replays. A story takes one
Claude call per day it was active, so steps stay small."""
"""Caps how many article fetches run at once inside one extraction step."""

_ACTIVE_USER_WINDOW_DAYS = 14
"""Feeds are rebuilt on ingest only for users who logged in within this
window (see `list_active_user_ids`). Anyone else gets a refresh when they
next log in (`UserManager.on_after_login` in api/auth.py)."""

"""How many readers one `learn-entity-signals` step handles. Each reader is
two small SQL reads and one replace, so a step stays short while the step
count (which Inngest bills) stays low."""


@get_inngest_client().create_function(
    fn_id="process-ingested-entries",
    trigger=inngest.TriggerEvent(event="news/entries.ingested"),
    retries=_INGESTION_RETRIES,
    concurrency=[inngest.Concurrency(limit=_INGESTION_CONCURRENCY_LIMIT)],
)
async def process_ingested_entries(ctx: inngest.Context) -> None:
    entry_ids = ctx.event.data["entry_ids"]
    await _extract_content(ctx, entry_ids)
    await _tag(ctx, entry_ids)
    await _group(ctx, entry_ids)
    await _assign_story_updates(ctx, entry_ids)
    await _write_story_overviews(ctx, entry_ids)
    await _flag_breaking_updates(ctx)
    await _compute_top_story_candidates(ctx)
    user_ids = await _refresh_active_feed_caches(ctx)
    await _request_story_texts(ctx, user_ids)


async def _extract_content(ctx: inngest.Context, entry_ids: list[str]) -> None:
    async def load_entries() -> list[dict[str, str]]:
        async with SessionLocal() as db:
            entries = await get_news_entries(entry_ids, db)
            return [{"id": entry.id, "url": entry.url} for entry in entries]

    entries = await ctx.step.run("load-entries", load_entries)

    async def extract_one(entry: dict[str, str]) -> None:
        async with SessionLocal() as db:
            await extract_content_for_entry(entry["id"], entry["url"], db)

    for index, chunk in enumerate(batched(entries, _ENTRIES_PER_STEP)):

        async def extract_chunk(chunk: tuple[dict[str, str], ...] = chunk) -> None:
            semaphore = asyncio.Semaphore(_EXTRACTION_PARALLELISM_PER_STEP)

            async def bounded(entry: dict[str, str]) -> bool:
                async with semaphore:
                    return await attempt_entry(
                        lambda: extract_one(entry), f"extract {entry['id']}"
                    )

            succeeded = await asyncio.gather(*(bounded(entry) for entry in chunk))
            raise_if_all_failed(succeeded, "extract")

        await ctx.step.run(f"extract-chunk-{index}", extract_chunk)


async def _tag(ctx: inngest.Context, entry_ids: list[str]) -> None:
    async def classify_and_tag() -> None:
        async with SessionLocal() as db:
            await classify_and_tag_news_entries(entry_ids, db)

    await ctx.step.run("classify-and-tag", classify_and_tag)


async def _group(ctx: inngest.Context, entry_ids: list[str]) -> None:
    async def group_one(entry_id: str, pool: CandidatePool) -> None:
        async with SessionLocal() as db:
            await group_news_entry(entry_id, db, pool)

    for index, chunk in enumerate(batched(entry_ids, _ENTRIES_PER_STEP)):
        # Sequential on purpose: two same-story entries grouped concurrently
        # could each miss the other and open two separate stories. The pool
        # of candidate embeddings is read once per step and shared.
        async def group_chunk(chunk: tuple[str, ...] = chunk) -> None:
            async with SessionLocal() as db:
                pool = await load_candidate_pool(db)
            succeeded = [
                await attempt_entry(
                    lambda entry_id=entry_id: group_one(entry_id, pool),
                    f"group {entry_id}",
                )
                for entry_id in chunk
            ]
            raise_if_all_failed(succeeded, "group")

        await ctx.step.run(f"group-chunk-{index}", group_chunk)


async def _assign_story_updates(ctx: inngest.Context, entry_ids: list[str]) -> None:
    """Splits the stories the run's articles joined into updates. Never
    fails the run: a story whose call keeps failing keeps its articles where
    story matching put them."""

    async def find() -> dict[str, list[str]]:
        try:
            async with SessionLocal() as db:
                return await find_stories_to_assign(entry_ids, db)
        except Exception:
            logger.exception("Failed to find stories to split into updates")
            return {}

    stories = await ctx.step.run("find-stories-to-assign", find)

    async def assign_one(story_id: str, new_entry_ids: list[str]) -> None:
        async with SessionLocal() as db:
            await assign_story_updates(story_id, new_entry_ids, db)

    for index, chunk in enumerate(batched(sorted(stories), _STORIES_PER_STEP)):

        async def assign_chunk(chunk: tuple[str, ...] = chunk) -> None:
            semaphore = asyncio.Semaphore(_ASSIGNMENT_PARALLELISM_PER_STEP)

            async def bounded(story_id: str) -> bool:
                async with semaphore:
                    return await attempt_entry(
                        lambda: assign_one(story_id, stories[story_id]),
                        f"assign updates in story {story_id}",
                    )

            await asyncio.gather(*(bounded(story_id) for story_id in chunk))

        await ctx.step.run(f"assign-updates-chunk-{index}", assign_chunk)


async def _write_story_overviews(ctx: inngest.Context, entry_ids: list[str]) -> None:
    """Writes the TLDR of the stories the run's articles are in whose update
    count changed. Never fails the run."""

    async def find() -> list[str]:
        try:
            async with SessionLocal() as db:
                return await find_stories_needing_overview(entry_ids, db)
        except Exception:
            logger.exception("Failed to find stories needing an overview")
            return []

    story_ids = await ctx.step.run("find-stories-needing-overview", find)
    await write_story_overviews(ctx, story_ids)


async def _flag_breaking_updates(ctx: inngest.Context) -> None:
    """Judges the recent updates nobody has judged yet for breaking news.
    Runs after update assignment, so new developments are judged as
    themselves, and before the Top stories candidates and feed rebuilds,
    which read the flag. Never fails the run: unjudged updates are retried
    by the next one."""

    async def flag() -> int:
        try:
            async with SessionLocal() as db:
                return await flag_breaking_updates(datetime.now(UTC), db)
        except Exception:
            logger.exception("Failed to flag breaking updates")
            return 0

    await ctx.step.run("flag-breaking-updates", flag)


async def _compute_top_story_candidates(ctx: inngest.Context) -> None:
    async def compute() -> int:
        # A failed run leaves the previous sets in place, and Top stories
        # keeps serving them, so it must not stop the feed rebuilds.
        try:
            async with SessionLocal() as db:
                return await compute_top_story_candidates(datetime.now(UTC), db)
        except Exception:
            logger.exception(
                "Failed to compute top story candidates; keeping the previous sets"
            )
            return 0

    await ctx.step.run("compute-top-story-candidates", compute)


async def _refresh_active_feed_caches(ctx: inngest.Context) -> list[str]:
    async def load_user_ids() -> list[str]:
        since = datetime.now(UTC) - timedelta(days=_ACTIVE_USER_WINDOW_DAYS)
        async with SessionLocal() as db:
            user_ids = await list_active_user_ids(since, db)
            return [str(user_id) for user_id in user_ids]

    user_ids = await ctx.step.run("load-active-user-ids", load_user_ids)

    for user_id in user_ids:

        async def refresh(user_id: str = user_id) -> None:
            async with SessionLocal() as db:
                await refresh_feed_cache_for_user(user_id, db)

        await ctx.step.run(f"refresh-{user_id}", refresh)

    return user_ids


async def _request_story_texts(ctx: inngest.Context, user_ids: list[str]) -> None:
    async def request() -> None:
        async with SessionLocal() as db:
            await request_story_texts(user_ids, db)

    await ctx.step.run("request-story-texts", request)


"""Stories written per step. Their LLM calls run concurrently inside it."""
