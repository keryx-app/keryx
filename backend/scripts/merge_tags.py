"""One-off data migration (KER-145): consolidates several overly-granular
Tag rows into broader ones, removes the catch-all US Sports tag, and adds
three more specific sports tags in its place.

Run once against production via `railway run python scripts/merge_tags.py`
(same convention as scripts/seed_tags.py / scripts/seed_regions.py, but
invoked directly by path rather than via `docker compose --profile seed`,
since this never needs to run again after the one time it's applied to
production -- scripts/data/tags.json is updated alongside this script so a
fresh environment's seed_tags.py run lands on the same end state without
ever running this). Safe to re-run: every step below is guarded by a lookup
against current state (api.services.tag_merging), so an interrupted run
picks up where it left off instead of erroring or duplicating work.

Run this BEFORE any `seed_tags.py` run against the same database that uses
the post-merge scripts/data/tags.json (e.g. this branch's deploy
reaching a `docker compose --profile seed` run). seed_tags.py is
additive-only -- it would create a fresh `International Affairs` category
while `World` still exists on an unmigrated database, and this script's
rename step degrades to a logged warning (not a crash) if that happens,
but it leaves `World` behind as an orphaned category needing manual
cleanup rather than cleanly renaming it.

This only remaps existing tag_id/preference references -- it never re-runs
LLM classification on historical entries.
"""

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.ranking.service.feed import refresh_feed_cache_for_user
from api.domains.taxonomy.service.tags import (
    list_tag_categories,
    list_tags,
    register_tag,
)
from api.domains.users.crud.users import select_all_user_ids
from api.platform.database import SessionLocal
from api.services.tag_merging import MERGE_GROUPS, merge_tag_group, remove_tag_entirely

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

REMOVED_TAG_TITLE = "US Sports"
NEW_SPORTS_TAG_TITLES = ["American Football", "Baseball", "Basketball"]
SPORTS_CATEGORY_NAME = "Sports"


async def _add_new_sports_tags(db: AsyncSession) -> None:
    categories_by_name = {c.name: c for c in await list_tag_categories(db)}
    sports_category = categories_by_name.get(SPORTS_CATEGORY_NAME)
    if sports_category is None:
        logger.warning(
            "Skipping new sports tags: %r category not found (has seed_tags run?)",
            SPORTS_CATEGORY_NAME,
        )
        return

    existing_titles = {tag.title for tag in await list_tags(db)}
    for title in NEW_SPORTS_TAG_TITLES:
        if title in existing_titles:
            logger.info("Skipping existing tag: %s", title)
            continue
        await register_tag(title, sports_category.id, db)
        logger.info("Created tag: %s", title)


async def merge_tags() -> None:
    async with SessionLocal() as db:
        for group in MERGE_GROUPS:
            await merge_tag_group(group, db)

        await remove_tag_entirely(REMOVED_TAG_TITLE, db)
        await _add_new_sports_tags(db)

        user_ids = await select_all_user_ids(db)
        for user_id in user_ids:
            await refresh_feed_cache_for_user(user_id, db)
        logger.info("Refreshed feed cache for %d user(s)", len(user_ids))


def main() -> None:
    asyncio.run(merge_tags())


if __name__ == "__main__":
    main()
