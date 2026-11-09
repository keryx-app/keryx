"""Inngest function definitions.

Three functions chained by events: `extract_news_content` fetches and
parses each newly-ingested entry's article page (in steps of
`_ENTRIES_PER_STEP` entries, each entry retried on its own inside the step,
so a single blocked or slow site never affects the rest of the batch),
then sends `news/entries.content-extracted`. `tag_news_entries`
subscribes to that event, classifies using the extracted content plus the
title, then sends `news/entries.tagged`. `group_news_entries` subscribes to
that and clusters same-story entries via embedding similarity.

Kept intentionally thin -- the real logic lives in
`api.services.content_extraction`, `api.services.tagging`, and
`api.services.grouping`, which is what gets unit tested. See this package's
usage in `backend/tests/integration/api/routers/test_inngest.py` for why
this module has no direct unit test of its own.

`schedule_newsletters` is the one cron-triggered function: every hour it
records a delivery for each reader whose newsletter is due (see
`api.services.newsletters.schedule_due_newsletters`) and emits one
`newsletter/requested` event per new delivery.
`deliver_newsletter` handles each `newsletter/requested` event in three steps
(prepare, generate, send), so a retried send never writes the summary again.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from itertools import batched

import inngest
from api.crud.news import select_news_entries_by_ids
from api.crud.summaries import select_summary_status
from api.crud.users import select_all_user_ids
from api.database import SessionLocal
from api.inngest.client import get_inngest_client
from api.services.content_extraction import extract_content_for_entry
from api.services.grouping import group_news_entry
from api.services.news import refresh_feed_cache_for_user
from api.services.newsletters import (
    fail_newsletter_delivery,
    generate_newsletter,
    prepare_newsletter,
    schedule_due_newsletters,
    send_newsletter,
)
from api.services.pubsub import publish_summary_event
from api.services.summaries import generate_summary_content
from api.services.tagging import classify_and_tag_news_entries
from infrastructure.models.summary import SummaryStatus

logger = logging.getLogger(__name__)

_EXTRACTION_CONCURRENCY_LIMIT = 5
"""Caps how many article fetches run in parallel within a single
`extract_news_content` run, so a large ingest batch doesn't fire dozens of
concurrent requests at external sites at once."""

_EXTRACTION_RETRIES = 2
"""A couple of attempts for transient fetch failures (timeout, connection
error, 429, 5xx -- see `api.services.content_extraction`). An explicit
block or an unparsable page is never retried regardless of this setting,
since that logic returns normally instead of raising."""

_NEWSLETTER_DELIVERY_RETRIES = 3
"""Retries per step. Mostly for Resend errors on `send`; a failed summary
never raises (it marks the delivery failed), so the LLM isn't retried."""

_NEWSLETTER_DELIVERY_CONCURRENCY_LIMIT = 5
"""Caps how many newsletters are written and sent at once, so a busy hour
doesn't flood the LLM or Resend with parallel requests."""

_GROUPING_CONCURRENCY_LIMIT = 5
"""Caps how many embedding/title-generation calls (Voyage AI, Claude) run
in parallel within a single `group_news_entries` run."""

_GROUPING_RETRIES = 2
"""A couple of attempts per entry if its embedding or title-generation call
fails -- `api.services.grouping.group_news_entry` doesn't distinguish
transient from permanent failures itself (unlike content extraction's
HTTP-status-based classification), so any exception is retried up to this
many times before that entry is left ungrouped for this run."""

_ENTRIES_PER_STEP = 10
"""How many entries one extraction or grouping step handles. Inngest bills
every step, so one step per entry made these two loops most of the monthly
execution count. Batching trades per-entry step retries for the in-process
attempts in `_attempt_entry`."""

_ATTEMPTS_PER_ENTRY = 3
"""In-step attempts per entry before it's logged and skipped, standing in
for the per-entry Inngest retries a single-entry step used to get."""

_EXTRACTION_PARALLELISM_PER_STEP = 5
"""Caps how many article fetches run at once inside one extraction step."""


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
    fn_id="extract-news-content",
    trigger=inngest.TriggerEvent(event="news/entries.ingested"),
    retries=_EXTRACTION_RETRIES,
    concurrency=[inngest.Concurrency(limit=_EXTRACTION_CONCURRENCY_LIMIT)],
)
async def extract_news_content(ctx: inngest.Context) -> None:
    entry_ids = ctx.event.data["entry_ids"]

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

    async def send_content_extracted_event() -> None:
        await get_inngest_client().send(
            inngest.Event(
                name="news/entries.content-extracted", data={"entry_ids": entry_ids}
            )
        )

    await ctx.step.run("send-content-extracted-event", send_content_extracted_event)


@get_inngest_client().create_function(
    fn_id="tag-news-entries",
    trigger=inngest.TriggerEvent(event="news/entries.content-extracted"),
)
async def tag_news_entries(ctx: inngest.Context) -> None:
    entry_ids = ctx.event.data["entry_ids"]

    async def classify_and_tag() -> None:
        async with SessionLocal() as db:
            await classify_and_tag_news_entries(entry_ids, db)

    await ctx.step.run("classify-and-tag", classify_and_tag)

    async def send_tagged_event() -> None:
        await get_inngest_client().send(
            inngest.Event(name="news/entries.tagged", data={"entry_ids": entry_ids})
        )

    await ctx.step.run("send-tagged-event", send_tagged_event)


@get_inngest_client().create_function(
    fn_id="group-news-entries",
    trigger=inngest.TriggerEvent(event="news/entries.tagged"),
    retries=_GROUPING_RETRIES,
    concurrency=[inngest.Concurrency(limit=_GROUPING_CONCURRENCY_LIMIT)],
)
async def group_news_entries(ctx: inngest.Context) -> None:
    entry_ids = ctx.event.data["entry_ids"]

    async def group_one(entry_id: str) -> None:
        async with SessionLocal() as db:
            await group_news_entry(entry_id, db)

    for index, chunk in enumerate(batched(entry_ids, _ENTRIES_PER_STEP)):
        # Sequential on purpose: two same-story entries grouped concurrently
        # could each miss the other and open two separate groups.
        async def group_chunk(chunk: tuple[str, ...] = chunk) -> None:
            succeeded = [
                await _attempt_entry(
                    lambda entry_id=entry_id: group_one(entry_id), f"group {entry_id}"
                )
                for entry_id in chunk
            ]
            _raise_if_all_failed(succeeded, "group")

        await ctx.step.run(f"group-chunk-{index}", group_chunk)

    async def send_grouped_event() -> None:
        await get_inngest_client().send(
            inngest.Event(name="news/entries.grouped", data={"entry_ids": entry_ids})
        )

    await ctx.step.run("send-grouped-event", send_grouped_event)


@get_inngest_client().create_function(
    fn_id="refresh-user-feed-cache",
    trigger=inngest.TriggerEvent(event="news/user-feed.invalidated"),
)
async def refresh_user_feed_cache(ctx: inngest.Context) -> None:
    user_id = ctx.event.data["user_id"]

    async def refresh() -> None:
        async with SessionLocal() as db:
            await refresh_feed_cache_for_user(user_id, db)

    await ctx.step.run("refresh", refresh)


_FEED_REFRESH_CONCURRENCY_LIMIT = 5
"""Caps how many users' feed caches are rebuilt in parallel within a single
`refresh_feed_caches` run."""

_FEED_REFRESH_RETRIES = 2


@get_inngest_client().create_function(
    fn_id="refresh-feed-caches",
    trigger=inngest.TriggerEvent(event="news/entries.grouped"),
    retries=_FEED_REFRESH_RETRIES,
    concurrency=[inngest.Concurrency(limit=_FEED_REFRESH_CONCURRENCY_LIMIT)],
)
async def refresh_feed_caches(ctx: inngest.Context) -> None:
    async def load_user_ids() -> list[str]:
        async with SessionLocal() as db:
            user_ids = await select_all_user_ids(db)
            return [str(user_id) for user_id in user_ids]

    user_ids = await ctx.step.run("load-user-ids", load_user_ids)

    for user_id in user_ids:

        async def refresh(user_id: str = user_id) -> None:
            async with SessionLocal() as db:
                await refresh_feed_cache_for_user(user_id, db)

        await ctx.step.run(f"refresh-{user_id}", refresh)


@get_inngest_client().create_function(
    fn_id="generate-summary",
    trigger=inngest.TriggerEvent(event="summary/requested"),
)
async def generate_summary(ctx: inngest.Context) -> None:
    summary_id = ctx.event.data["summary_id"]
    user_id = ctx.event.data["user_id"]
    topics = ctx.event.data["topics"]

    async def generate() -> None:
        async with SessionLocal() as db:
            await generate_summary_content(summary_id, topics, db)

    await ctx.step.run("generate-summary-content", generate)

    async def get_status() -> SummaryStatus | None:
        async with SessionLocal() as db:
            return await select_summary_status(summary_id, db)

    status = await ctx.step.run("select-summary-status", get_status)
    if status is not None:
        await publish_summary_event(user_id, summary_id, SummaryStatus(status))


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
