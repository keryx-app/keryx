"""Give every seeded tagged entry its own story and update.

`seed_news.py` tags its entries directly, so they never pass through
`api.services.grouping`, which does this during real ingestion. Every tagged
entry not already in an update (`seed_news_groups.py` puts two in a shared
one) becomes a story of its own, keyed by the entry's id.

It then joins the two oldest seeded Politics entries (`Politics update 5`
and `6`) into one story with two updates, titled `SEEDED_STORY_TITLE`, so
the Briefing has an item that is "part of a bigger story" for
`e2e/briefing.spec.ts` (KER-227). The Briefing keeps one update per story,
so it shows `Politics update 5` with `Politics update 6` as the earlier one.

Runs after `seed_news_groups`. Safe to re-run.
"""

import asyncio
import logging

from api.crud.news import select_news_entry_ids_by_external_ids
from api.crud.stories import (
    insert_missing_story_updates,
    merge_stories,
    select_stories_of_entries,
    update_story_title,
)
from api.database import SessionLocal

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# The older entry first: its story survives the merge.
STORY_ENTRY_EXTERNAL_IDS = ["e2e-seed:politics:6", "e2e-seed:politics:5"]
SEEDED_STORY_TITLE = "Seeded Politics story"


async def seed_story_updates() -> None:
    async with SessionLocal() as db:
        await insert_missing_story_updates(db)
        logger.info("Gave seeded tagged entries their own story updates")
        await _seed_multi_update_story(db)


async def _seed_multi_update_story(db) -> None:
    older, newer = [
        await select_news_entry_ids_by_external_ids([external_id], db)
        for external_id in STORY_ENTRY_EXTERNAL_IDS
    ]
    if not older or not newer:
        logger.warning("Skipping the multi-update story: seeded Politics missing")
        return
    stories = {
        entry_id: story.id
        for story in await select_stories_of_entries([*older, *newer], db)
        for entry_id in story.matched_entry_ids
    }
    target, other = stories.get(older[0]), stories.get(newer[0])
    if target is None or other is None:
        logger.warning("Skipping the multi-update story: no story updates yet")
        return
    if target != other:
        await merge_stories(target, [other], db)
    await update_story_title(target, SEEDED_STORY_TITLE, db)
    logger.info("Seeded the multi-update story %s", SEEDED_STORY_TITLE)


def main() -> None:
    asyncio.run(seed_story_updates())


if __name__ == "__main__":
    main()
