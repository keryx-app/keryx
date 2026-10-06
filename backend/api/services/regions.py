"""Service-layer functions for the region catalog.

Thin validation wrapper around api/crud/regions.py: used today only by
scripts/seed_regions.py, which is why there is no `modify`/`remove` here --
the catalog is static (see docs/superpowers/specs/
2026-10-06-regional-context-design.md, "Catalog seeding"). KER-141 extends
this module with the `/me/regions` preference read/write functions.
"""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.regions import (
    RegionItem,
    insert_region,
    select_region_by_id,
    select_region_by_name,
    select_regions,
)
from infrastructure.models.news import RegionKind

logger = logging.getLogger(__name__)


class DuplicateRegionNameError(ValueError):
    def __init__(self, name: str):
        self.name = name
        super().__init__(f"Region name already exists: {name}")


class RegionParentNotFoundError(ValueError):
    def __init__(self, parent_id: str):
        self.parent_id = parent_id
        super().__init__(f"Unknown parent region id: {parent_id}")


async def list_regions(db: AsyncSession) -> list[RegionItem]:
    return await select_regions(db)


async def register_region(
    name: str, kind: RegionKind, parent_id: str | None, db: AsyncSession
) -> RegionItem:
    if parent_id is not None:
        parent = await select_region_by_id(parent_id, db)
        if parent is None:
            raise RegionParentNotFoundError(parent_id)

    existing = await select_region_by_name(name, db)
    if existing is not None:
        raise DuplicateRegionNameError(name)

    return await insert_region(name, kind, parent_id, db)
