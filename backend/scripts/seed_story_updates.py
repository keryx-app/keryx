"""Give every seeded tagged entry its own story and update.

`seed_news.py` tags its entries directly, so they never pass through
`api.domains.stories.service.grouping`, which does this during real ingestion. Every
tagged
entry not already in an update (`seed_news_groups.py` puts two in a shared
one) becomes a story of its own, keyed by the entry's id.

It then joins `Politics update 6`, `International Affairs update 6` (both
6 hours old) and `Politics update 5` (5 hours old) into one story with three
updates from two publishers, titled `SEEDED_STORY_TITLE`, with the TLDR
`SEEDED_STORY_TLDR` (as the story overview, KER-282, would write it):

- `e2e/story-page.spec.ts` (KER-230): the story page lists the three
  updates, `Politics update 5` first, under the TLDR (KER-285).
- `e2e/top-stories.spec.ts` (KER-228): two publishers is what Past week
  needs, and updates 5 and 6 hours old let the spec place a visit between
  them so the story is Updated.

Runs after `seed_news_groups`. Safe to re-run.
"""

import asyncio
import logging

from api.domains.news.crud.entries import select_news_entry_ids_by_external_ids
from api.domains.stories.crud.grouping import select_stories_of_entries
from api.domains.stories.crud.overview import update_story_overview
from api.domains.stories.crud.updates import (
    insert_missing_story_updates,
    merge_stories,
    update_story_title,
)
from api.platform.database import SessionLocal

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# The oldest entry first: its story survives the merge.
STORY_ENTRY_EXTERNAL_IDS = [
    "e2e-seed:politics:6",
    "e2e-seed:international-affairs:6",
    "e2e-seed:politics:5",
]
SEEDED_STORY_TITLE = "Seeded Politics story"
SEEDED_STORY_TLDR = (
    "Seeded politics and international affairs updates make up this story. "
    "Its latest update is Politics update 5."
)


async def seed_story_updates() -> None:
    async with SessionLocal() as db:
        await insert_missing_story_updates(db)
        logger.info("Gave seeded tagged entries their own story updates")
        await _seed_multi_update_story(db)


async def _seed_multi_update_story(db) -> None:
    entry_ids = await select_news_entry_ids_by_external_ids(
        STORY_ENTRY_EXTERNAL_IDS, db
    )
    if len(entry_ids) != len(STORY_ENTRY_EXTERNAL_IDS):
        logger.warning("Skipping the multi-update story: seeded entries missing")
        return
    stories = {
        entry_id: story.id
        for story in await select_stories_of_entries(entry_ids, db)
        for entry_id in story.matched_entry_ids
    }
    [oldest] = await select_news_entry_ids_by_external_ids(
        STORY_ENTRY_EXTERNAL_IDS[:1], db
    )
    target = stories.get(oldest)
    others = sorted({stories.get(e) for e in entry_ids} - {target})
    if target is None or None in others:
        logger.warning("Skipping the multi-update story: no story updates yet")
        return
    if others:
        await merge_stories(target, others, db)
    await update_story_title(target, SEEDED_STORY_TITLE, db)
    await update_story_overview(
        target, SEEDED_STORY_TLDR, len(STORY_ENTRY_EXTERNAL_IDS), db
    )
    logger.info("Seeded the multi-update story %s", SEEDED_STORY_TITLE)


def main() -> None:
    asyncio.run(seed_story_updates())


if __name__ == "__main__":
    main()
