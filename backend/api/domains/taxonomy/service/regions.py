"""The region catalog. Used by `GET /users/me/regions` (through the users
preference service) and scripts/seed_regions.py, which is why there is no
`modify`/`remove`: the catalog is static (KER-138, "Catalog seeding")."""

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.taxonomy.crud.regions import (
    insert_alliance_members,
    insert_region,
    select_region_by_id,
    select_region_by_name,
    select_regions,
)
from api.domains.taxonomy.types import RegionItem
from api.platform.errors import ConflictError, NotFoundError
from infrastructure.models.news import RegionKind


class DuplicateRegionNameError(ConflictError):
    def __init__(self, name: str):
        self.name = name
        super().__init__(f"Region name already exists: {name}")


class RegionParentNotFoundError(NotFoundError):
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


async def register_alliance_members(
    alliance_id: str, country_ids: list[str], db: AsyncSession
) -> None:
    await insert_alliance_members(alliance_id, country_ids, db)
