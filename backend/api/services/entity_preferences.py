"""A reader's entity rules (`follow`, `less`, `mute`; KER-193, KER-194).

Changing a rule rebuilds the reader's feed, current briefing and draft
synchronously, the same as a tag or region change
(`refresh_rankings_after_settings_change`), so the new rule shows straight
away. The `/users/me/entities` endpoints call these.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.entities import select_entity_exists
from api.crud.entity_preferences import (
    EntityPreferenceItem,
    delete_entity_preference,
    select_entity_preference,
    select_entity_preferences,
    upsert_entity_preference,
)
from api.services.briefings import refresh_rankings_after_settings_change
from infrastructure.models.user import EntityRule


class UnknownEntityError(LookupError):
    def __init__(self, entity_id: str):
        self.entity_id = entity_id
        super().__init__(f"Unknown entity id: {entity_id!r}")


async def _ensure_entity_exists(entity_id: str, db: AsyncSession) -> None:
    if not await select_entity_exists(entity_id, db):
        raise UnknownEntityError(entity_id)


async def list_entity_rules(
    user_id: uuid.UUID, db: AsyncSession
) -> list[EntityPreferenceItem]:
    """Every rule the reader set, most recently changed first."""
    return await select_entity_preferences(user_id, db)


async def set_entity_rule(
    user_id: uuid.UUID, entity_id: str, rule: EntityRule, db: AsyncSession
) -> EntityPreferenceItem:
    """Sets or changes the reader's rule for the entity, recomputes their
    rankings and returns the stored rule. Raises `UnknownEntityError` for an
    entity that doesn't exist."""
    await _ensure_entity_exists(entity_id, db)
    await upsert_entity_preference(user_id, entity_id, rule, db)
    await refresh_rankings_after_settings_change(user_id, db)
    stored = await select_entity_preference(user_id, entity_id, db)
    assert stored is not None, "the rule was just upserted"
    return stored


async def clear_entity_rule(
    user_id: uuid.UUID, entity_id: str, db: AsyncSession
) -> bool:
    """Removes the reader's rule for the entity. Recomputes their rankings
    only when there was a rule to remove. Returns whether there was one.
    Raises `UnknownEntityError` for an entity that doesn't exist."""
    await _ensure_entity_exists(entity_id, db)
    removed = await delete_entity_preference(user_id, entity_id, db)
    if removed:
        await refresh_rankings_after_settings_change(user_id, db)
    return removed
