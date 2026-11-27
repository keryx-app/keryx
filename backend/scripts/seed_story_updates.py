"""Mirror the e2e seed's groups and tagged entries into stories and updates.

`seed_news.py` tags its entries directly and `seed_news_groups.py` creates
its group directly, so neither passes through `api.services.grouping`, which
keeps stories and updates in step during real ingestion (KER-217). This
fills them in the same 1:1 way: the group becomes one story with one update
sharing its id, and every other tagged entry becomes a story of its own.

Runs after `seed_news_groups`. Safe to re-run: anything already mirrored is
left alone.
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
    logger.info("Mirrored seeded news groups and entries into story updates")


def main() -> None:
    asyncio.run(seed_story_updates())


if __name__ == "__main__":
    main()
