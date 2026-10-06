"""CRUD functions for the `regions` catalog.

Regions are a fixed, migration-seeded taxonomy (see docs/superpowers/specs/
2026-10-06-regional-context-design.md) -- there is no update/delete here,
only the reads and the single insert the seed script
(scripts/seed_regions.py) needs. `news_entry_regions` linking (KER-139) and
the `/me/regions` preference endpoints (KER-141) extend this module later.
"""

import logging

from pydantic import BaseModel
from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import Region, RegionKind

logger = logging.getLogger(__name__)


class RegionItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    name: str
    kind: RegionKind
    parent_id: str | None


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
