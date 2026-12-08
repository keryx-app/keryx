"""One-off backfill (KER-284): writes TLDRs for active stories with three or
more updates.

The story overview (KER-282) writes a TLDR only when a story's update count
changes, so stories that already had three or more updates when it shipped
have none until their next update. This writes one for every story with an
article in the last `_ACTIVE_DAYS` days that has three or more updates and
no overview for its current update count.

It writes TLDRs only: the title check (KER-283) is off, so the backfill
can't rewrite many titles at once. Titles are revised as new updates come
in. Each story gets one Claude Haiku call, `_PARALLELISM` at a time; a story
whose call keeps failing is skipped and still needs one. At the end one
`top_stories.updated` tells open Top stories to refetch.

In production, from the backend container:

    railway ssh --service backend
    uv run python -m scripts.backfill_story_tldrs --dry-run
    uv run python -m scripts.backfill_story_tldrs

Safe to re-run: a story already written for its current update count is
left out.
"""

import argparse
import asyncio
import logging
from datetime import UTC, datetime, timedelta

from api.domains.stories.service.overview import (
    find_active_stories_needing_tldr,
    notify_overviews_changed,
    write_story_overview,
)
from api.inngest.functions.steps import attempt_entry
from api.platform.database import SessionLocal

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_ACTIVE_DAYS = 14
_PARALLELISM = 5
_LOG_EVERY = 25


async def backfill_story_tldrs(dry_run: bool) -> None:
    since = datetime.now(UTC) - timedelta(days=_ACTIVE_DAYS)
    async with SessionLocal() as db:
        story_ids = await find_active_stories_needing_tldr(since, db)
    logger.info(
        "Found %d active stories with 3+ updates and no current TLDR",
        len(story_ids),
    )
    if dry_run or not story_ids:
        return

    semaphore = asyncio.Semaphore(_PARALLELISM)
    changed: list[str] = []
    done = 0

    async def write_one(story_id: str) -> None:
        async with SessionLocal() as db:
            if await write_story_overview(story_id, db, check_title=False):
                changed.append(story_id)

    async def bounded(story_id: str) -> bool:
        nonlocal done
        async with semaphore:
            succeeded = await attempt_entry(
                lambda: write_one(story_id), f"write the TLDR of story {story_id}"
            )
        done += 1
        if done % _LOG_EVERY == 0:
            logger.info("Wrote %d of %d TLDRs", done, len(story_ids))
        return succeeded

    results = await asyncio.gather(*(bounded(story_id) for story_id in story_ids))
    logger.info(
        "Wrote %d TLDRs, %d changed, %d failed",
        sum(results),
        len(changed),
        results.count(False),
    )
    if changed:
        await notify_overviews_changed(sorted(changed))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="only count the stories that need a TLDR; change nothing",
    )
    asyncio.run(backfill_story_tldrs(dry_run=parser.parse_args().dry_run))


if __name__ == "__main__":
    main()
