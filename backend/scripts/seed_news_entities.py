"""Link two of seed_entities.py's e2e entities to one seeded news entry.

e2e/news-entity-chips.spec.ts needs an entry in the feed that shows entity
chips. Entities normally reach entries through LLM classification during
ingestion, which the e2e stack doesn't run, so this links them directly.

Runs after seed_entities.py and seed_news.py. It uses `Cricket update 1`
because the Cricket topic pill filters the feed down to four entries, so
the spec always finds it on the first page.

Re-running is a no-op: existing links are kept (ON CONFLICT DO NOTHING in
`link_entities_to_news_entry`), and an entity id missing from the database
is skipped. That happens on a dev database that had already ingested one
of these names under another id (see seed_entities.py).
"""

import asyncio
import logging

from api.domains.news.crud.entries import select_news_entry_ids_by_external_ids
from api.domains.news.crud.entry_entities import link_entities_to_news_entry
from api.domains.taxonomy.crud.entities import select_entity_exists
from api.platform.database import SessionLocal
from scripts.seed_entities import E2E_ENTITIES

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ENTRY_EXTERNAL_ID = "e2e-seed:cricket:1"
# Ada Lovelace and Grace Hopper.
LINKED_ENTITY_IDS = [E2E_ENTITIES[0]["id"], E2E_ENTITIES[1]["id"]]


async def seed_news_entities() -> None:
    async with SessionLocal() as db:
        entry_ids = await select_news_entry_ids_by_external_ids([ENTRY_EXTERNAL_ID], db)
        if not entry_ids:
            logger.warning(
                "Skipping entity links: news entry %s not found (has seed_news run?)",
                ENTRY_EXTERNAL_ID,
            )
            return

        entity_ids = [
            entity_id
            for entity_id in LINKED_ENTITY_IDS
            if await select_entity_exists(entity_id, db)
        ]
        await link_entities_to_news_entry(entry_ids[0], entity_ids, db)
        logger.info(
            "Linked %d e2e entities to news entry %s",
            len(entity_ids),
            ENTRY_EXTERNAL_ID,
        )


def main() -> None:
    asyncio.run(seed_news_entities())


if __name__ == "__main__":
    main()
