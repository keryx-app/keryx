"""The entity catalog."""

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.taxonomy.crud.entities import select_entity_exists


async def entity_exists(entity_id: str, db: AsyncSession) -> bool:
    """Whether an entity with this id is stored."""
    return await select_entity_exists(entity_id, db)
