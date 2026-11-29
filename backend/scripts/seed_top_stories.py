"""Seed the shared Top stories candidates for e2e tests (KER-180, KER-237).

Real candidates come from the ingest pipeline
(api.domains.ranking.service.top_stories.compute_top_story_candidates, run after
extraction, tagging and grouping). e2e's seeded entries skip that pipeline
and have no extracted text. This gives each seeded entry a short body, then
computes `top_story_candidates` once, so Top stories has something to rank.

Runs after seed_news.py and seed_news_groups.py. Re-running converges: the
body is overwritten with the same text, and the candidates are replaced.
"""

import asyncio
import logging
from datetime import UTC, datetime

from api.domains.news.crud.entries import (
    select_news_entry_ids_by_external_ids,
    set_news_entry_content,
)
from api.domains.ranking.service.top_stories import compute_top_story_candidates
from api.platform.database import SessionLocal
from scripts.seed_news import EXTERNAL_ID_PREFIX, SEED_NEWS_ENTRIES

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SEED_BODY = (
    "Seeded article body for end-to-end tests. It stands in for the text the "
    "content extraction step would normally fetch from the article page."
)


def _seeded_external_ids() -> list[str]:
    ids = []
    for tag_title, (_source, count) in SEED_NEWS_ENTRIES.items():
        slug = tag_title.lower().replace(" ", "-")
        ids.extend(f"{EXTERNAL_ID_PREFIX}:{slug}:{n}" for n in range(1, count + 1))
    return ids


async def seed_top_stories() -> None:
    async with SessionLocal() as db:
        entry_ids = await select_news_entry_ids_by_external_ids(
            _seeded_external_ids(), db
        )
        for entry_id in entry_ids:
            await set_news_entry_content(entry_id, SEED_BODY, db)
        logger.info("Set a body on %d seeded entries", len(entry_ids))

        count = await compute_top_story_candidates(datetime.now(UTC), db)
        logger.info("Computed %d top story candidates", count)


def main() -> None:
    asyncio.run(seed_top_stories())


if __name__ == "__main__":
    main()
