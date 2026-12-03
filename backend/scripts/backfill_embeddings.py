"""One-off backfill (KER-270): matches to a story the articles whose
embedding call failed while Voyage AI was rate-limiting us.

Story matching makes each article a story of its own before it calls
Voyage. When the call kept failing, the article stayed on its own with no
embedding. Nothing retries it: ingestion only sends new articles down the
pipeline, and an article with no embedding is left out of the pool later
articles are compared against.

This runs story matching again for those articles (the last 14 days, oldest
first, one at a time so two missed articles about the same event can still
find each other), then splits the stories they joined into updates. The
next ingestion run recomputes breaking-news flags, Top stories and feed
caches, so this leaves them alone.

Run it only once Voyage works again. In production, from the backend
container:

    railway ssh --service backend
    uv run python -m scripts.backfill_embeddings

Safe to re-run: an article drops out of the selection once it has an
embedding. It stops early after `_MAX_CONSECUTIVE_FAILURES` failures in a
row, which usually means Voyage is still failing.
"""

import asyncio
import logging

from api.domains.stories.service.grouping import (
    find_unembedded_entries,
    group_news_entry,
    load_candidate_pool,
)
from api.domains.stories.service.updates import (
    assign_story_updates,
    find_stories_to_assign,
)
from api.inngest.functions.steps import attempt_entry
from api.platform.database import SessionLocal

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_MAX_CONSECUTIVE_FAILURES = 5


async def _group_entries(entry_ids: list[str]) -> list[str]:
    """Matches each article to a story, sharing one candidate pool. Returns
    the ids that succeeded."""
    async with SessionLocal() as db:
        pool = await load_candidate_pool(db)

    async def group_one(entry_id: str) -> None:
        async with SessionLocal() as db:
            await group_news_entry(entry_id, db, pool)

    grouped: list[str] = []
    consecutive_failures = 0
    for index, entry_id in enumerate(entry_ids, start=1):
        if await attempt_entry(
            lambda entry_id=entry_id: group_one(entry_id), f"group {entry_id}"
        ):
            grouped.append(entry_id)
            consecutive_failures = 0
        else:
            consecutive_failures += 1
            if consecutive_failures >= _MAX_CONSECUTIVE_FAILURES:
                logger.error(
                    "Stopping after %d failures in a row; is Voyage working?",
                    consecutive_failures,
                )
                break
        if index % 25 == 0:
            logger.info("Grouped %d of %d articles", index, len(entry_ids))
    return grouped


async def _assign_updates(entry_ids: list[str]) -> int:
    """Splits the stories the articles joined into updates. Returns how
    many stories were split."""
    async with SessionLocal() as db:
        stories = await find_stories_to_assign(entry_ids, db)

    async def assign_one(story_id: str) -> None:
        async with SessionLocal() as db:
            await assign_story_updates(story_id, stories[story_id], db)

    assigned = 0
    for story_id in sorted(stories):
        if await attempt_entry(
            lambda story_id=story_id: assign_one(story_id),
            f"assign updates in story {story_id}",
        ):
            assigned += 1
    return assigned


async def backfill_embeddings() -> None:
    async with SessionLocal() as db:
        entry_ids = await find_unembedded_entries(db)
    logger.info("Found %d articles with no embedding", len(entry_ids))
    if not entry_ids:
        return

    grouped = await _group_entries(entry_ids)
    logger.info("Grouped %d of %d articles", len(grouped), len(entry_ids))
    if not grouped:
        return

    assigned = await _assign_updates(grouped)
    logger.info("Split %d stories into updates", assigned)


def main() -> None:
    asyncio.run(backfill_embeddings())


if __name__ == "__main__":
    main()
