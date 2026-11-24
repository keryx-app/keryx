import logging

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import Entity, news_entry_entities

logger = logging.getLogger(__name__)


class EntityItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    name: str


async def select_entity_names_by_link_count(limit: int, db: AsyncSession) -> list[str]:
    """The `limit` entity names linked to the most news entries, most-linked
    first (ties broken by name). Fed to the LLM as a canonical vocabulary so
    it reuses an established spelling instead of inventing an alias. Entities
    with zero links are still included (they sort last) so a freshly-created
    entity is available to the very next classification run."""
    link_count = func.count(news_entry_entities.c.news_entry_id)
    stmt = (
        select(Entity.name)
        .outerjoin(news_entry_entities, news_entry_entities.c.entity_id == Entity.id)
        .group_by(Entity.id, Entity.name)
        .order_by(link_count.desc(), Entity.name.asc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    return [name for (name,) in result.all()]


async def select_entity_exists(entity_id: str, db: AsyncSession) -> bool:
    """Whether an entity with this id is stored."""
    stmt = select(select(Entity.id).where(Entity.id == entity_id).exists())
    return bool(await db.scalar(stmt))


def _dedupe_case_insensitively(names: list[str]) -> dict[str, str]:
    """{casefolded_key: first-seen original spelling}."""
    by_key: dict[str, str] = {}
    for name in names:
        by_key.setdefault(name.casefold(), name)
    return by_key


async def get_or_create_entities(names: list[str], db: AsyncSession) -> dict[str, str]:
    """Maps every distinct (case-insensitively) name in `names` to an
    `Entity.id`, creating rows that don't exist yet.

    Insert uses ON CONFLICT DO NOTHING against the `lower(name)` unique
    index so two concurrent classification runs extracting the same entity
    converge instead of one raising IntegrityError; the row is then read
    back in the follow-up SELECT regardless of which run created it.
    """
    if not names:
        return {}

    by_key = _dedupe_case_insensitively(names)
    keys = list(by_key)

    async def _load() -> dict[str, str]:
        rows = await db.execute(
            select(Entity.id, Entity.name).where(func.lower(Entity.name).in_(keys))
        )
        return {name.casefold(): id_ for id_, name in rows.all()}

    existing = await _load()
    missing = [by_key[k] for k in keys if k not in existing]
    if missing:
        await db.execute(
            insert(Entity)
            .values([{"name": name} for name in missing])
            .on_conflict_do_nothing()
        )
        await db.commit()
        existing = await _load()

    return {
        name: existing[name.casefold()]
        for name in dict.fromkeys(names)
        if name.casefold() in existing
    }


async def link_entities_to_news_entry(
    news_entry_id: str, entity_ids: list[str], db: AsyncSession
) -> None:
    """Links each of `entity_ids` to `news_entry_id`. Rows that already exist
    are left untouched (ON CONFLICT DO NOTHING) so an Inngest step retry
    re-running classification for the same entry converges rather than
    raising on the composite primary key."""
    if not entity_ids:
        return

    await db.execute(
        insert(news_entry_entities)
        .values(
            [
                {"news_entry_id": news_entry_id, "entity_id": entity_id}
                for entity_id in entity_ids
            ]
        )
        .on_conflict_do_nothing()
    )
    await db.commit()
