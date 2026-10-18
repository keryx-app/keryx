"""Service-layer functions for the region catalog and each user's region
preferences.

The catalog half is a thin validation wrapper around api/crud/regions.py:
used today only by scripts/seed_regions.py, which is why there is no
`modify`/`remove` for the catalog itself -- it is static (KER-138,
"Catalog seeding"). `list_region_preferences`/`set_region_preferences`
(KER-141) are the preference half, mirroring `list_tag_preferences`/
`set_tag_preferences` (api/services/users.py): `set_region_preferences`
owns the validation (duplicate ids, unknown ids) and replace-then-refresh
orchestration; `list_region_preferences` is thin orchestration over two
crud calls, covered by the router integration tests rather than here.

Only countries and alliances can carry a preference (KER-149). Areas are
still listed -- a country's `parent_id` is its area, which the settings UI
groups countries by -- but always at `normal`, and an attempt to set a
preference on one is rejected the same way as any other unknown id.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.regions import (
    RegionItem,
    insert_alliance_members,
    insert_region,
    replace_region_preferences,
    select_region_by_id,
    select_region_by_name,
    select_region_preferences,
    select_regions,
)
from api.services.news import refresh_feed_cache_for_user
from infrastructure.models.news import RegionKind
from infrastructure.models.user import RegionPreference


class DuplicateRegionNameError(ValueError):
    def __init__(self, name: str):
        self.name = name
        super().__init__(f"Region name already exists: {name}")


class RegionParentNotFoundError(ValueError):
    def __init__(self, parent_id: str):
        self.parent_id = parent_id
        super().__init__(f"Unknown parent region id: {parent_id}")


class UnknownRegionsError(ValueError):
    def __init__(self, unknown_ids: set[str]):
        self.unknown_ids = unknown_ids
        super().__init__(f"Unknown region ids: {sorted(unknown_ids)}")


class DuplicateRegionIdsError(ValueError):
    def __init__(self, duplicate_ids: set[str]):
        self.duplicate_ids = duplicate_ids
        super().__init__(f"Duplicate region ids: {sorted(duplicate_ids)}")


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


class RegionPreferenceItem(RegionItem):
    preference: RegionPreference
    explicit: bool


async def list_region_preferences(
    user_id: uuid.UUID, db: AsyncSession
) -> list[RegionPreferenceItem]:
    regions = await select_regions(db)
    overrides = await select_region_preferences(user_id, db)
    return [
        RegionPreferenceItem(
            id=region.id,
            name=region.name,
            kind=region.kind,
            parent_id=region.parent_id,
            preference=overrides.get(region.id, RegionPreference.NORMAL),
            explicit=region.id in overrides,
        )
        for region in regions
    ]


async def set_region_preferences(
    user_id: uuid.UUID,
    requested: list[tuple[str, RegionPreference]],
    db: AsyncSession,
) -> list[RegionPreferenceItem]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for region_id, _ in requested:
        if region_id in seen:
            duplicates.add(region_id)
        seen.add(region_id)
    if duplicates:
        raise DuplicateRegionIdsError(duplicates)

    known_ids = {
        region.id
        for region in await select_regions(db)
        if region.kind != RegionKind.AREA
    }
    unknown = seen - known_ids
    if unknown:
        raise UnknownRegionsError(unknown)

    await replace_region_preferences(user_id, dict(requested), db)
    await refresh_feed_cache_for_user(user_id, db)
    return await list_region_preferences(user_id, db)
