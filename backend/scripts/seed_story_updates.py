"""Give every seeded tagged entry its own story and update.

`seed_news.py` tags its entries directly, so they never pass through
`api.services.grouping`, which does this during real ingestion. Every tagged
entry not already in an update (`seed_news_groups.py` puts two in a shared
one) becomes a story of its own, keyed by the entry's id.

Runs after `seed_news_groups`. Safe to re-run.
"""

import asyncio
import logging

from api.crud.stories import insert_missing_story_updates
from api.database import SessionLocal

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def seed_story_updates() -> None:
    async with SessionLocal() as db:
        await insert_missing_story_updates(db)
    logger.info("Gave seeded tagged entries their own story updates")


def main() -> None:
    asyncio.run(seed_story_updates())


if __name__ == "__main__":
    main()
