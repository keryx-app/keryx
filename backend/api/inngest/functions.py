"""Inngest function definitions.

Two functions chained by events: `extract_news_content` fetches and parses
each newly-ingested entry's article page (one Inngest step per entry, so a
single blocked or slow site never affects the rest of the batch), then
sends `news/entries.content-extracted`. `tag_news_entries` subscribes to
that event and classifies using the extracted content plus the title.

Kept intentionally thin -- the real logic lives in
`api.services.content_extraction` and `api.services.tagging`, which is what
gets unit tested. See this package's usage in
`backend/tests/integration/api/routers/test_inngest.py` for why this module
has no direct unit test of its own. See
`docs/superpowers/specs/2026-09-16-article-content-extraction-design.md`
and `docs/superpowers/specs/2026-08-09-llm-news-tagging-design.md`.
"""

import inngest
from api.crud.news import select_news_entries_by_ids
from api.database import SessionLocal
from api.inngest.client import get_inngest_client
from api.services.content_extraction import extract_content_for_entry
from api.services.tagging import classify_and_tag_news_entries

_EXTRACTION_CONCURRENCY_LIMIT = 5
"""Caps how many article fetches run in parallel within a single
`extract_news_content` run, so a large ingest batch doesn't fire dozens of
concurrent requests at external sites at once."""

_EXTRACTION_RETRIES = 2
"""A couple of attempts for transient fetch failures (timeout, connection
error, 429, 5xx -- see `api.services.content_extraction`). An explicit
block or an unparsable page is never retried regardless of this setting,
since that logic returns normally instead of raising."""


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

    for entry in entries:

        async def extract(entry: dict[str, str] = entry) -> None:
            async with SessionLocal() as db:
                await extract_content_for_entry(entry["id"], entry["url"], db)

        await ctx.step.run(f"extract-{entry['id']}", extract)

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
