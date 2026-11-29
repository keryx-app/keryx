"""Queries for the `regions` catalog and `alliance_memberships`.

Regions are a fixed, script-seeded taxonomy (KER-138): there is no
update/delete, only the reads and the inserts scripts/seed_regions.py needs
(`insert_region`, `insert_alliance_members`)."""

from sqlalchemy import insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.taxonomy.types import RegionItem
from infrastructure.models.news import (
    Region,
    RegionKind,
    alliance_memberships,
)


async def insert_region(
    name: str, kind: RegionKind, parent_id: str | None, db: AsyncSession
) -> RegionItem:
    stmt = (
        insert(Region)
        .values(name=name, kind=kind, parent_id=parent_id)
        .returning(Region)
    )
    result = await db.execute(stmt)
    await db.commit()
    created = result.fetchone()[0]
    return RegionItem.model_validate(created)


async def insert_alliance_members(
    alliance_id: str, country_ids: list[str], db: AsyncSession
) -> None:
    """Records each country in `country_ids` as a member of `alliance_id`.
    Existing memberships are left untouched (ON CONFLICT DO NOTHING), so
    re-running the seed script converges."""
    if not country_ids:
        return

    await db.execute(
        pg_insert(alliance_memberships)
        .values(
            [
                {"alliance_id": alliance_id, "country_id": country_id}
                for country_id in country_ids
            ]
        )
        .on_conflict_do_nothing()
    )
    await db.commit()


async def select_regions(db: AsyncSession) -> list[RegionItem]:
    q = select(Region)
    result = await db.execute(q)
    return [RegionItem.model_validate(row[0]) for row in result.fetchall()]


async def select_region_by_name(name: str, db: AsyncSession) -> RegionItem | None:
    q = select(Region).where(Region.name == name)
    result = await db.execute(q)
    row = result.fetchone()
    return RegionItem.model_validate(row[0]) if row else None


async def select_region_by_id(region_id: str, db: AsyncSession) -> RegionItem | None:
    q = select(Region).where(Region.id == region_id)
    result = await db.execute(q)
    row = result.fetchone()
    return RegionItem.model_validate(row[0]) if row else None
