"""The entity catalog."""

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.taxonomy.crud.entities import (
    get_or_create_entities,
    select_entity_exists,
)


async def entity_exists(entity_id: str, db: AsyncSession) -> bool:
    """Whether an entity with this id is stored."""
    return await select_entity_exists(entity_id, db)


async def ensure_entities(names: list[str], db: AsyncSession) -> dict[str, str]:
    """Maps every distinct (case-insensitively) name to an entity id,
    creating the entities that don't exist yet."""
    return await get_or_create_entities(names, db)
