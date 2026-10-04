"""Seed a single deterministic news group for e2e tests.

Real groups only ever come from `api.services.grouping`'s async LLM
clustering pass over embeddings, triggered during ingestion -- the e2e
stack doesn't run ingestion/clustering (no `inngest`/`cron-ingest` service
in the e2e docker-compose profile), the same reason `seed_news.py` bypasses
RSS ingestion for standalone entries. Without this script, `/news` never
has a `group` feed item for `e2e/news-groups.spec.ts` to assert against.

This groups the two oldest of `seed_news.py`'s seeded "AI" entries (`AI
update 7` and `AI update 8`, external ids `e2e-seed:ai:7`/`:8`) directly via
`api.crud.news_groups.create_news_group`, bypassing embeddings/clustering
entirely. Deliberately NOT the two newest (`update 1`/`update 2`): grouping
those would remove `AI update 1` -- and one page-1 slot -- from the default,
nothing-muted feed view that `e2e/news-topics.spec.ts` already asserts on.
The two oldest are seeded 7h/8h old, which scores well below every other
seeded topic's ~1h-old entries (see `_RECENCY_WEIGHT`/`_HALF_LIFE_HOURS` in
`api/crud/news_scoring.py`), so the resulting group never displaces
anything on that default view's first page.

Both grouped entries come from TechCrunch, the one source seeded as
paywalled (see seed_news.py's SEED_NEWS_ENTRIES comment), so this group
comes out fully paywalled -- e2e/news-paywall.spec.ts relies on that to
assert a fully-paywalled group disappears entirely under `hide_paywalled`.

Guarded by `select_news_group_id_by_title` so re-seeding converges to the
same state instead of creating a duplicate group every run, mirroring
`seed_tags.py`'s check-then-create pattern.
"""

import asyncio
import logging

from api.crud.news import select_news_entry_ids_by_external_ids
from api.crud.news_groups import create_news_group, select_news_group_id_by_title
from api.crud.tags import select_tag_by_title
from api.database import SessionLocal

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# The two oldest of seed_news.py's SEED_NEWS_ENTRIES["AI"] entries (tag
# title "AI" -> slug "ai", n=7 and n=8).
GROUP_ENTRY_EXTERNAL_IDS = ["e2e-seed:ai:7", "e2e-seed:ai:8"]
GROUP_TITLE = "AI and the future of work"
GROUP_TAG_TITLE = "AI"


async def seed_news_groups() -> None:
    async with SessionLocal() as db:
        existing_group_id = await select_news_group_id_by_title(GROUP_TITLE, db)
        if existing_group_id is not None:
            logger.info("Skipping existing news group: %s", GROUP_TITLE)
            return

        tag = await select_tag_by_title(GROUP_TAG_TITLE, db)
        if tag is None:
            logger.warning(
                "Skipping news group seed: tag %s not found (has seed_tags run?)",
                GROUP_TAG_TITLE,
            )
            return

        entry_ids = await select_news_entry_ids_by_external_ids(
            GROUP_ENTRY_EXTERNAL_IDS, db
        )
        if len(entry_ids) != len(GROUP_ENTRY_EXTERNAL_IDS):
            logger.warning(
                "Skipping news group seed: expected %d seeded AI entries, found %d "
                "(has seed_news run?)",
                len(GROUP_ENTRY_EXTERNAL_IDS),
                len(entry_ids),
            )
            return

        group_id = await create_news_group(GROUP_TITLE, tag.id, entry_ids, db)
        logger.info(
            "Seeded news group %s (%s) with %d entries",
            GROUP_TITLE,
            group_id,
            len(entry_ids),
        )


def main() -> None:
    asyncio.run(seed_news_groups())


if __name__ == "__main__":
    main()
