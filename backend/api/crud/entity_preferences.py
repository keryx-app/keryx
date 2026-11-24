"""Data-access layer for the `user_entity_preferences` table: a reader's
explicit `follow`, `less` or `mute` rule per entity.

One row per (user, entity), enforced by the composite primary key. The upsert
changes the rule in place with ON CONFLICT DO UPDATE, keeping `created_at`
and setting `updated_at` to now(). A reader with no rule for an entity has no
row.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import Select, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import Entity
from infrastructure.models.user import EntityRule, UserEntityPreference


class EntityPreferenceItem(BaseModel):
    entity_id: str
    entity_name: str
    rule: EntityRule
    created_at: datetime
    updated_at: datetime


def _build_preferences_query(user_id: uuid.UUID) -> Select:
    """The reader's rules joined with each entity's name."""
    return (
        select(
            UserEntityPreference.entity_id,
            Entity.name.label("entity_name"),
            UserEntityPreference.rule,
            UserEntityPreference.created_at,
            UserEntityPreference.updated_at,
        )
        .join(Entity, Entity.id == UserEntityPreference.entity_id)
        .where(UserEntityPreference.user_id == user_id)
    )


async def select_entity_preferences(
    user_id: uuid.UUID, db: AsyncSession
) -> list[EntityPreferenceItem]:
    """Every rule the reader has set, with the entity's name, most recently
    changed first. Ties break by entity name, case-insensitively."""
    stmt = _build_preferences_query(user_id).order_by(
        UserEntityPreference.updated_at.desc(), func.lower(Entity.name)
    )
    result = await db.execute(stmt)
    return [EntityPreferenceItem.model_validate(row._asdict()) for row in result]


async def select_entity_preference(
    user_id: uuid.UUID, entity_id: str, db: AsyncSession
) -> EntityPreferenceItem | None:
    """The reader's rule for one entity, or None when they set none."""
    stmt = _build_preferences_query(user_id).where(
        UserEntityPreference.entity_id == entity_id
    )
    row = (await db.execute(stmt)).one_or_none()
    return None if row is None else EntityPreferenceItem.model_validate(row._asdict())


async def upsert_entity_preference(
    user_id: uuid.UUID, entity_id: str, rule: EntityRule, db: AsyncSession
) -> None:
    """Sets the reader's rule for the entity, replacing any rule already
    there. `created_at` keeps its first value; `updated_at` becomes now()."""
    stmt = (
        insert(UserEntityPreference)
        .values(user_id=user_id, entity_id=entity_id, rule=rule)
        .on_conflict_do_update(
            index_elements=[
                UserEntityPreference.user_id,
                UserEntityPreference.entity_id,
            ],
            set_={"rule": rule, "updated_at": func.now()},
        )
    )
    await db.execute(stmt)
    await db.commit()


async def delete_entity_preference(
    user_id: uuid.UUID, entity_id: str, db: AsyncSession
) -> bool:
    """Removes the reader's rule for the entity. Returns whether there was
    one to remove."""
    result = await db.execute(
        delete(UserEntityPreference).where(
            UserEntityPreference.user_id == user_id,
            UserEntityPreference.entity_id == entity_id,
        )
    )
    await db.commit()
    return result.rowcount > 0


async def select_muted_entity_ids(user_id: uuid.UUID, db: AsyncSession) -> list[str]:
    """Ids of the entities the reader muted, sorted for a stable result."""
    stmt = (
        select(UserEntityPreference.entity_id)
        .where(
            UserEntityPreference.user_id == user_id,
            UserEntityPreference.rule == EntityRule.MUTE,
        )
        .order_by(UserEntityPreference.entity_id)
    )
    result = await db.execute(stmt)
    return [row.entity_id for row in result]
