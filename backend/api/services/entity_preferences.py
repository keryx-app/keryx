"""A reader's entity rules (`follow`, `less`, `mute`; KER-194).

Changing a rule rebuilds the reader's feed, current briefing and draft
synchronously, the same as a tag or region change
(`refresh_rankings_after_settings_change`), so the new rule shows straight
away. KER-193's endpoints call these.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.entity_preferences import (
    delete_entity_preference,
    upsert_entity_preference,
)
from api.services.briefings import refresh_rankings_after_settings_change
from infrastructure.models.user import EntityRule


async def set_entity_rule(
    user_id: uuid.UUID, entity_id: str, rule: EntityRule, db: AsyncSession
) -> None:
    """Sets or changes the reader's rule for the entity, then recomputes
    their rankings."""
    await upsert_entity_preference(user_id, entity_id, rule, db)
    await refresh_rankings_after_settings_change(user_id, db)


async def clear_entity_rule(
    user_id: uuid.UUID, entity_id: str, db: AsyncSession
) -> bool:
    """Removes the reader's rule for the entity. Recomputes their rankings
    only when there was a rule to remove. Returns whether there was one."""
    removed = await delete_entity_preference(user_id, entity_id, db)
    if removed:
        await refresh_rankings_after_settings_change(user_id, db)
    return removed
