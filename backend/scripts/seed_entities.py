"""Seed a few entities with fixed ids for e2e.

Entities normally only come from LLM classification during ingestion,
which the e2e stack doesn't run, and there is no endpoint to look one up
by name. e2e/settings-entities.spec.ts sets rules on these ids directly
through `PUT /users/me/entities/{entity_id}`.

ON CONFLICT DO NOTHING (no target) skips a row whose id or
case-insensitive name already exists, so re-running is a no-op and a dev
database that already ingested one of these names keeps its own row.
"""

import asyncio
import logging

from sqlalchemy.dialects.postgresql import insert

from api.platform.database import SessionLocal
from infrastructure.models.news import Entity

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

E2E_ENTITIES = [
    {"id": "e2e00000-0000-4000-8000-000000000001", "name": "Ada Lovelace"},
    {"id": "e2e00000-0000-4000-8000-000000000002", "name": "Grace Hopper"},
    {"id": "e2e00000-0000-4000-8000-000000000003", "name": "Alan Turing"},
]


async def seed_entities() -> None:
    async with SessionLocal() as db:
        result = await db.execute(
            insert(Entity)
            .values(E2E_ENTITIES)
            .on_conflict_do_nothing()
            .returning(Entity.id)
        )
        await db.commit()
        logger.info("Seeded %d new e2e entities", len(result.all()))


def main() -> None:
    asyncio.run(seed_entities())


if __name__ == "__main__":
    main()
