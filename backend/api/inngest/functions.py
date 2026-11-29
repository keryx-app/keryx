"""Inngest function definitions.

`process_ingested_entries` runs the whole pipeline for one ingestion batch
(`news/entries.ingested`) in a single run, so an ingest costs one run instead
of four event-chained ones: it fetches and parses each entry's article page,
classifies using the extracted content plus the title, matches each entry to
a story via embedding similarity, splits the stories it touched into updates
by development (one Claude call per story, api.services.story_updates),
recomputes the shared
story candidates for the Briefing (api.services.story_candidates) and for
Top stories (api.services.top_stories), then
rebuilds the feed cache of every user who logged in within the last 14 days.
Extraction and grouping run `_ENTRIES_PER_STEP` entries per step, each entry
retried on its own inside the step, so a single blocked site or failed
embedding never affects the rest of the batch. Each per-user refresh rebuilds
the reader's feed and their briefing draft (`api.services.briefings`).
After the per-user refreshes, the ingest stage asks once for headline and
summary text for the updates in every active reader's Top stories
(`briefing/stories.selected`, KER-236). The login refresh asks for its one
reader. `generate_story_texts` writes the texts (`api.services.story_texts`)
and tells open Top stories and story pages over SSE (`top_stories.updated`,
`story.updated`).

Kept intentionally thin -- the real logic lives in
`api.services.content_extraction`, `api.services.tagging`,
`api.services.grouping`, `api.services.story_updates` and
`api.services.story_candidates`, which is what
gets unit tested. The tests in
`backend/tests/unit/api/inngest/test_functions.py` only check how steps are
wired together.

Two functions run on a cron. `schedule_newsletters`, every hour, records a
delivery for each reader whose newsletter is due (see
`api.services.newsletters.schedule_due_newsletters`) and emits one
`newsletter/requested` event per new delivery. `learn_entity_signals`, daily
at 03:00 UTC, learns each reader's entity interests from the last 30 days of
article opens (`api.services.entity_signals`): one step to prepare the run,
one per `_ENTITY_SIGNAL_USERS_PER_STEP` readers, and one to prune rows older
than the run.
`deliver_newsletter` handles each `newsletter/requested` event in three steps
(prepare, generate, send), so a retried send never writes the summary again.
"""

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime, timedelta
from itertools import batched

import inngest
from api.crud.news import select_news_entries_by_ids
from api.crud.users import select_active_user_ids
from api.database import SessionLocal
from api.inngest.client import get_inngest_client
from api.services.briefings import refresh_reader_rankings
from api.services.content_extraction import extract_content_for_entry
from api.services.entity_signals import (
    EntitySignalRun,
    learn_entity_signals_for_user,
    prepare_entity_signal_run,
    prune_entity_signals,
)
from api.services.grouping import (
    CandidatePool,
    group_news_entry,
    load_candidate_pool,
)
from api.services.newsletters import (
    fail_newsletter_delivery,
    generate_newsletter,
    prepare_newsletter,
    schedule_due_newsletters,
    send_newsletter,
)
from api.services.story_candidates import compute_story_candidates
from api.services.story_resplit import (
    RESPLIT_EVENT,
    find_stories_to_resplit,
    resplit_story,
)
from api.services.story_texts import (
    STORIES_SELECTED_EVENT,
    notify_story_texts_ready,
    request_story_texts,
    write_story_texts,
)
from api.services.story_updates import assign_story_updates, find_stories_to_assign
from api.services.tagging import classify_and_tag_news_entries
from api.services.top_stories import compute_top_story_candidates

logger = logging.getLogger(__name__)

_INGESTION_CONCURRENCY_LIMIT = 5
"""Caps how many ingestion batches are processed at once, so a backlog
doesn't fire dozens of concurrent requests at external sites, Voyage AI or
Claude."""

_INGESTION_RETRIES = 2
"""Retries per step. Single-entry failures are retried inside the step (see
`_attempt_entry`), so these mostly cover shared outages: the database, the
tagging LLM call, or every entry in a step failing at once."""

_NEWSLETTER_DELIVERY_RETRIES = 3
"""Retries per step. Mostly for Resend errors on `send`; a failed summary
never raises (it marks the delivery failed), so the LLM isn't retried."""

_NEWSLETTER_DELIVERY_CONCURRENCY_LIMIT = 5
"""Caps how many newsletters are written and sent at once, so a busy hour
doesn't flood the LLM or Resend with parallel requests."""

_ENTRIES_PER_STEP = 10
"""How many entries one extraction or grouping step handles. Inngest bills
every step, so one step per entry made these two loops most of the monthly
execution count. Batching trades per-entry step retries for the in-process
attempts in `_attempt_entry`."""

_ATTEMPTS_PER_ENTRY = 3
"""In-step attempts per entry before it's logged and skipped, standing in
for the per-entry Inngest retries a single-entry step used to get."""

_EXTRACTION_PARALLELISM_PER_STEP = 5

_STORIES_PER_STEP = 10
"""How many stories one update-assignment step handles (one Claude call
each), run `_ASSIGNMENT_PARALLELISM_PER_STEP` at a time."""

_ASSIGNMENT_PARALLELISM_PER_STEP = 5

_RESPLIT_STORIES_PER_STEP = 5
"""How many stories one re-split backfill step replays. A story takes one
Claude call per day it was active, so steps stay small."""
"""Caps how many article fetches run at once inside one extraction step."""

_ACTIVE_USER_WINDOW_DAYS = 14
"""Feeds are rebuilt on ingest only for users who logged in within this
window (see `select_active_user_ids`). Anyone else gets a refresh when they
next log in (`UserManager.on_after_login` in api/auth.py)."""

_ENTITY_SIGNAL_USERS_PER_STEP = 25
"""How many readers one `learn-entity-signals` step handles. Each reader is
two small SQL reads and one replace, so a step stays short while the step
count (which Inngest bills) stays low."""


async def _attempt_entry(work: Callable[[], Awaitable[None]], label: str) -> bool:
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


def _raise_if_all_failed(succeeded: Sequence[bool], action: str) -> None:
    """When every entry in a step failed, the cause is likely shared (the
    database, Voyage AI or Claude being down), so let Inngest retry the
    whole step later instead of moving on."""
    if succeeded and not any(succeeded):
        raise RuntimeError(f"Every entry in this step failed to {action}")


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
    await _compute_story_candidates(ctx)
    await _compute_top_story_candidates(ctx)
    user_ids = await _refresh_active_feed_caches(ctx)
    await _request_story_texts(ctx, user_ids)


async def _extract_content(ctx: inngest.Context, entry_ids: list[str]) -> None:
    async def load_entries() -> list[dict[str, str]]:
        async with SessionLocal() as db:
            entries = await select_news_entries_by_ids(entry_ids, db)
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
                    return await _attempt_entry(
                        lambda: extract_one(entry), f"extract {entry['id']}"
                    )

            succeeded = await asyncio.gather(*(bounded(entry) for entry in chunk))
            _raise_if_all_failed(succeeded, "extract")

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
                await _attempt_entry(
                    lambda entry_id=entry_id: group_one(entry_id, pool),
                    f"group {entry_id}",
                )
                for entry_id in chunk
            ]
            _raise_if_all_failed(succeeded, "group")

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
                    return await _attempt_entry(
                        lambda: assign_one(story_id, stories[story_id]),
                        f"assign updates in story {story_id}",
                    )

            await asyncio.gather(*(bounded(story_id) for story_id in chunk))

        await ctx.step.run(f"assign-updates-chunk-{index}", assign_chunk)


async def _compute_story_candidates(ctx: inngest.Context) -> None:
    async def compute() -> int:
        # Nothing reads the candidates yet, and a failed run leaves the
        # previous set in place, so a failure here must not stop the feed
        # rebuilds that follow.
        try:
            async with SessionLocal() as db:
                return await compute_story_candidates(datetime.now(UTC), db)
        except Exception:
            logger.exception(
                "Failed to compute story candidates; keeping the previous set"
            )
            return 0

    await ctx.step.run("compute-story-candidates", compute)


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
            user_ids = await select_active_user_ids(since, db)
            return [str(user_id) for user_id in user_ids]

    user_ids = await ctx.step.run("load-active-user-ids", load_user_ids)

    for user_id in user_ids:

        async def refresh(user_id: str = user_id) -> None:
            async with SessionLocal() as db:
                await refresh_reader_rankings(user_id, db)

        await ctx.step.run(f"refresh-{user_id}", refresh)

    return user_ids


async def _request_story_texts(ctx: inngest.Context, user_ids: list[str]) -> None:
    async def request() -> None:
        async with SessionLocal() as db:
            await request_story_texts(user_ids, db)

    await ctx.step.run("request-story-texts", request)


@get_inngest_client().create_function(
    fn_id="refresh-user-feed-cache-on-login",
    trigger=inngest.TriggerEvent(event="news/user.logged-in"),
)
async def refresh_user_feed_cache_on_login(ctx: inngest.Context) -> None:
    """Not debounced: a login is a single event, and a debounce would delay
    the returning reader's refresh."""
    user_id = ctx.event.data["user_id"]

    async def refresh() -> None:
        async with SessionLocal() as db:
            await refresh_reader_rankings(user_id, db)
            await request_story_texts([user_id], db)

    await ctx.step.run("refresh", refresh)


_STORY_TEXTS_PER_STEP = 10
"""Stories written per step. Their LLM calls run concurrently inside it."""


@get_inngest_client().create_function(
    fn_id="generate-story-texts",
    trigger=inngest.TriggerEvent(event=STORIES_SELECTED_EVENT),
    # The key is the sorted ids plus the UTC hour
    # (api.services.story_texts.story_texts_event), so the same set is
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


@get_inngest_client().create_function(
    fn_id="schedule-newsletters",
    trigger=inngest.TriggerCron(cron="0 * * * *"),
)
async def schedule_newsletters(ctx: inngest.Context) -> None:
    async def schedule() -> list[str]:
        async with SessionLocal() as db:
            return await schedule_due_newsletters(datetime.now(UTC), db)

    # Its own step so a failed event send retries without scheduling again:
    # the deliveries are already committed and `next_send_at` has moved on.
    delivery_ids = await ctx.step.run("schedule-due-newsletters", schedule)
    if not delivery_ids:
        return

    await ctx.step.send_event(
        "request-newsletter-deliveries",
        [
            # Inngest drops a repeat event with the same id, so re-sending
            # after a retried step never requests the same delivery twice.
            inngest.Event(
                id=f"newsletter-requested-{delivery_id}",
                name="newsletter/requested",
                data={"delivery_id": delivery_id},
            )
            for delivery_id in delivery_ids
        ],
    )


async def mark_newsletter_delivery_failed(ctx: inngest.Context) -> None:
    """`deliver-newsletter`'s failure handler: once a step has used up its
    retries, records the delivery as failed with the last error."""
    delivery_id = ctx.event.data["event"]["data"]["delivery_id"]
    error = (ctx.event.data.get("error") or {}).get("message") or "Delivery failed"
    async with SessionLocal() as db:
        await fail_newsletter_delivery(delivery_id, error, db)


@get_inngest_client().create_function(
    fn_id="deliver-newsletter",
    trigger=inngest.TriggerEvent(event="newsletter/requested"),
    retries=_NEWSLETTER_DELIVERY_RETRIES,
    concurrency=[inngest.Concurrency(limit=_NEWSLETTER_DELIVERY_CONCURRENCY_LIMIT)],
    on_failure=mark_newsletter_delivery_failed,
)
async def deliver_newsletter(ctx: inngest.Context) -> None:
    delivery_id = ctx.event.data["delivery_id"]

    async def prepare() -> dict | None:
        async with SessionLocal() as db:
            return await prepare_newsletter(delivery_id, db)

    prepared = await ctx.step.run("prepare", prepare)
    if prepared is None:
        return

    async def generate() -> bool:
        async with SessionLocal() as db:
            return await generate_newsletter(
                delivery_id, prepared["summary_id"], prepared["topics"], db
            )

    # Separate steps: Inngest memoises each one, so a retried `send` doesn't
    # run the LLM again.
    if not await ctx.step.run("generate", generate):
        return

    async def send() -> None:
        async with SessionLocal() as db:
            await send_newsletter(delivery_id, db)

    await ctx.step.run("send", send)


@get_inngest_client().create_function(
    fn_id="learn-entity-signals",
    trigger=inngest.TriggerCron(cron="0 3 * * *"),
    retries=_INGESTION_RETRIES,
    concurrency=[inngest.Concurrency(limit=1)],
)
async def learn_entity_signals(ctx: inngest.Context) -> None:
    async def prepare() -> dict:
        async with SessionLocal() as db:
            run = await prepare_entity_signal_run(datetime.now(UTC), db)
            return run.model_dump(mode="json")

    run = EntitySignalRun.model_validate(await ctx.step.run("prepare-run", prepare))

    async def learn_one(user_id: uuid.UUID) -> None:
        async with SessionLocal() as db:
            await learn_entity_signals_for_user(user_id, run, db)

    for index, chunk in enumerate(batched(run.user_ids, _ENTITY_SIGNAL_USERS_PER_STEP)):

        async def learn_chunk(chunk=chunk) -> None:
            succeeded = [
                await _attempt_entry(
                    lambda user_id=user_id: learn_one(user_id),
                    f"learn entity signals for {user_id}",
                )
                for user_id in chunk
            ]
            _raise_if_all_failed(succeeded, "learn entity signals")

        await ctx.step.run(f"learn-chunk-{index}", learn_chunk)

    async def prune() -> int:
        async with SessionLocal() as db:
            return await prune_entity_signals(run, db)

    await ctx.step.run("prune-stale-signals", prune)


@get_inngest_client().create_function(
    fn_id="resplit-recent-stories",
    trigger=inngest.TriggerEvent(event=RESPLIT_EVENT),
    # One backfill at a time; a second request while one runs waits.
    concurrency=[inngest.Concurrency(limit=1)],
)
async def resplit_recent_stories(ctx: inngest.Context) -> dict[str, int]:
    """The KER-223 backfill: replays the update assignment over every recent
    story still held in a single update (`api.services.story_resplit`)."""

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
                await _attempt_entry(
                    lambda story_id=story_id: resplit_one(story_id, created),
                    f"re-split story {story_id}",
                )
            return sum(created)

        updates_created += await ctx.step.run(f"resplit-chunk-{index}", resplit_chunk)

    logger.info(
        "Re-split %d stories, creating %d updates", len(story_ids), updates_created
    )
    return {"stories": len(story_ids), "updates_created": updates_created}
