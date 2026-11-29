"""One-off backfill: populate `user_feed_items` for every existing user.

Run once after deploying the feed-cache migration and the rest of this
feature, so `GET /news` has a warm cache for every user from the start
instead of an empty feed until their next tag-preference change or
the next ingestion cycle. Safe to re-run -- `refresh_feed_cache_for_user`
fully replaces each user's cache rows, so running this twice just
recomputes the same ranking.

Also run as the last step of `docker compose --profile seed run seed`
(see docker-compose.yaml), so local dev and e2e get a warm cache for the
seeded users too.
"""

import asyncio
import logging

from api.domains.ranking.service.feed import refresh_feed_cache_for_user
from api.domains.users.crud.users import select_all_user_ids
from api.platform.database import SessionLocal

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def backfill_feed_cache() -> None:
    async with SessionLocal() as db:
        user_ids = await select_all_user_ids(db)
        for user_id in user_ids:
            await refresh_feed_cache_for_user(user_id, db)
            logger.info("Refreshed feed cache for user %s", user_id)
        logger.info("Backfilled feed cache for %d user(s)", len(user_ids))


def main() -> None:
    asyncio.run(backfill_feed_cache())


if __name__ == "__main__":
    main()
