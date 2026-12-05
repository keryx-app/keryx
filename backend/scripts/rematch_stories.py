"""One-off backfill (KER-275): re-embeds and re-matches the articles of the
last 14 days now that story matching embeds the headline and RSS summary
(KER-274) instead of the headline and extracted text.

The old embeddings split one event into several stories whenever text
extraction failed for some of its articles (KER-272). This:

1. Gives the articles the feeds still list the RSS summary they were stored
   without. Feeds list about a day of articles, so older ones are
   re-embedded from their headline alone.
2. Re-embeds every article in a story from the last 14 days, `_BATCH_SIZE`
   per Voyage call, oldest first.
3. Re-matches each one against the new embeddings, oldest first. Stories it
   bridges are merged and keep their updates. Only a story of a single
   article has that article moved, into the latest update of the story it
   joins (`api.domains.stories.service.rematch`).
4. Splits the stories that gained such an article into updates.

The next ingestion run recomputes breaking-news flags, Top stories and feed
caches, so this leaves them alone.

In production, from the backend container:

    railway ssh --service backend
    uv run python -m scripts.rematch_stories --dry-run
    uv run python -m scripts.rematch_stories

Safe to re-run: the same text gives the same embedding, and stories already
joined stay joined. It stops before re-matching after
`_MAX_CONSECUTIVE_FAILURES` failed Voyage calls in a row, which usually
means Voyage is rate-limiting or down.
"""

import argparse
import asyncio
import logging
from itertools import batched

from api.domains.news.service.ingestion import refresh_news_entry_summaries
from api.domains.stories.service.grouping import load_candidate_pool
from api.domains.stories.service.rematch import (
    find_story_entries,
    reembed_news_entries,
    rematch_news_entry,
)
from api.inngest.functions.steps import attempt_entry
from api.platform.database import SessionLocal
from scripts.backfill_embeddings import _assign_updates

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_BATCH_SIZE = 100
"""Articles per Voyage call: far under its 1,000-text limit, and a headline
plus summary is short, so far under the token limit too."""

_MAX_CONSECUTIVE_FAILURES = 5


async def _reembed(entry_ids: list[str]) -> bool:
    """Re-embeds `entry_ids` a batch at a time. Returns False when it gave up
    after too many failed batches in a row."""

    async def reembed_batch(batch: list[str]) -> None:
        async with SessionLocal() as db:
            await reembed_news_entries(batch, db)

    batches = [list(batch) for batch in batched(entry_ids, _BATCH_SIZE)]
    consecutive_failures = 0
    for index, batch in enumerate(batches, start=1):
        if await attempt_entry(
            lambda batch=batch: reembed_batch(batch), f"re-embed batch {index}"
        ):
            consecutive_failures = 0
        else:
            consecutive_failures += 1
            if consecutive_failures >= _MAX_CONSECUTIVE_FAILURES:
                logger.error(
                    "Stopping after %d failed batches in a row; is Voyage working?",
                    consecutive_failures,
                )
                return False
        logger.info("Re-embedded batch %d of %d", index, len(batches))
    return True


async def _rematch(entry_ids: list[str]) -> list[str]:
    """Re-matches each article against one pool of the new embeddings.
    Returns the articles that moved into another story."""
    async with SessionLocal() as db:
        pool = await load_candidate_pool(db)

    moved: list[str] = []

    async def rematch_one(entry_id: str) -> None:
        async with SessionLocal() as db:
            moved.extend(await rematch_news_entry(entry_id, db, pool))

    for index, entry_id in enumerate(entry_ids, start=1):
        await attempt_entry(
            lambda entry_id=entry_id: rematch_one(entry_id), f"re-match {entry_id}"
        )
        if index % 100 == 0:
            logger.info("Re-matched %d of %d articles", index, len(entry_ids))
    return moved


async def rematch_stories(dry_run: bool) -> None:
    async with SessionLocal() as db:
        entry_ids = await find_story_entries(db)
    batches = -(-len(entry_ids) // _BATCH_SIZE)
    logger.info(
        "Found %d articles in stories (%d Voyage calls)", len(entry_ids), batches
    )
    if dry_run or not entry_ids:
        return

    async with SessionLocal() as db:
        refreshed = await refresh_news_entry_summaries(db)
    logger.info("Gave %d articles their RSS summary", refreshed)

    if not await _reembed(entry_ids):
        return

    moved = await _rematch(entry_ids)
    logger.info("Moved %d articles into another story", len(moved))
    if not moved:
        return

    assigned = await _assign_updates(moved)
    logger.info("Split %d stories into updates", assigned)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="only count the articles and Voyage calls; change nothing",
    )
    asyncio.run(rematch_stories(dry_run=parser.parse_args().dry_run))


if __name__ == "__main__":
    main()
