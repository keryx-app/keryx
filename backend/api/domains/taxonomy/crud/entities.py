"""Queries for the `entities` catalog: lookup and get-or-create by name."""

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import Entity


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
