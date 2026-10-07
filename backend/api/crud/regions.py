"""CRUD functions for the `regions` catalog.

Regions are a fixed, script-seeded taxonomy (KER-138) -- there is no
update/delete here, only the reads, the single insert the seed script
(scripts/seed_regions.py) needs, and `link_regions_to_news_entry` (KER-139),
which persists the LLM's region tags. The `/me/regions` preference
endpoints (KER-141) extend this module later.
"""

import logging

from pydantic import BaseModel
from sqlalchemy import insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import (
    Region,
    RegionKind,
    RegionRole,
    news_entry_regions,
)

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


async def link_regions_to_news_entry(
    news_entry_id: str, region_roles: dict[str, RegionRole], db: AsyncSession
) -> None:
    """Links each region id in `region_roles` (region_id -> role) to
    `news_entry_id`. Rows that already exist are left untouched (ON
    CONFLICT DO NOTHING) so an Inngest step retry re-running classification
    for the same entry converges rather than raising on the composite
    primary key -- same convention as `link_entities_to_news_entry`
    (api/crud/entities.py)."""
    if not region_roles:
        return

    await db.execute(
        pg_insert(news_entry_regions)
        .values(
            [
                {"news_entry_id": news_entry_id, "region_id": region_id, "role": role}
                for region_id, role in region_roles.items()
            ]
        )
        .on_conflict_do_nothing()
    )
    await db.commit()
