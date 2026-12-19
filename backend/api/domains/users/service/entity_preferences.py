"""A reader's entity rules (`follow`, `less`, `mute`; KER-193, KER-194).

The `/users/me/entities` endpoints call these, then rebuild the reader's feed
synchronously (the same as a tag or region change) so the new rule shows
straight away.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.taxonomy.service.entities import entity_exists
from api.domains.users.crud.entity_preferences import (
    delete_entity_preference,
    select_entity_preference,
    select_entity_preferences,
    select_muted_entity_ids,
    upsert_entity_preference,
)
from api.domains.users.types import EntityPreferenceItem
from api.platform.errors import NotFoundError
from infrastructure.models.user import EntityRule


class UnknownEntityError(NotFoundError):
    def __init__(self, entity_id: str):
        self.entity_id = entity_id
        super().__init__(f"Unknown entity id: {entity_id!r}")


async def _ensure_entity_exists(entity_id: str, db: AsyncSession) -> None:
    if not await entity_exists(entity_id, db):
        raise UnknownEntityError(entity_id)


async def list_entity_rules(
    user_id: uuid.UUID, db: AsyncSession
) -> list[EntityPreferenceItem]:
    """Every rule the reader set, most recently changed first."""
    return await select_entity_preferences(user_id, db)


async def set_entity_rule(
    user_id: uuid.UUID, entity_id: str, rule: EntityRule, db: AsyncSession
) -> EntityPreferenceItem:
    """Sets or changes the reader's rule for the entity and returns the stored
    rule. Raises `UnknownEntityError` for an entity that doesn't exist."""
    await _ensure_entity_exists(entity_id, db)
    await upsert_entity_preference(user_id, entity_id, rule, db)
    stored = await select_entity_preference(user_id, entity_id, db)
    assert stored is not None, "the rule was just upserted"
    return stored


async def clear_entity_rule(
    user_id: uuid.UUID, entity_id: str, db: AsyncSession
) -> bool:
    """Removes the reader's rule for the entity and returns whether there was
    one (the caller only rebuilds the feed when there was). Raises
    `UnknownEntityError` for an entity that doesn't exist."""
    await _ensure_entity_exists(entity_id, db)
    return await delete_entity_preference(user_id, entity_id, db)


async def muted_entity_ids(user_id: uuid.UUID, db: AsyncSession) -> list[str]:
    """Ids of the entities the reader muted, sorted for a stable result."""
    return await select_muted_entity_ids(user_id, db)
