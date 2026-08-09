"""Inngest function definitions.

Kept intentionally thin -- the single step delegates straight into
`api.services.tagging.classify_and_tag_news_entries`, which is what's
actually unit tested (see `api/services/tagging.py` and
`docs/superpowers/specs/2026-08-09-llm-news-tagging-design.md`, Testing
section). See this package's `functions.py` usage in
`backend/tests/integration/api/routers/test_inngest.py` for why this
module has no direct unit test of its own.
"""

import inngest
from api.database import SessionLocal
from api.inngest.client import get_inngest_client
from api.services.tagging import classify_and_tag_news_entries


@get_inngest_client().create_function(
    fn_id="tag-news-entries",
    trigger=inngest.TriggerEvent(event="news/entries.ingested"),
)
async def tag_news_entries(ctx: inngest.Context) -> None:
    entry_ids = ctx.event.data["entry_ids"]

    async def classify_and_tag() -> None:
        async with SessionLocal() as db:
            await classify_and_tag_news_entries(entry_ids, db)

    await ctx.step.run("classify-and-tag", classify_and_tag)
