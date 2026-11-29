"""Legacy: each user's region preferences (KER-141), mirroring
`list_tag_preferences`/`set_tag_preferences` (api/services/users.py).
`set_region_preferences` owns the validation (duplicate ids, unknown ids) and
the replace-then-refresh orchestration. Moves to the users domain in KER-252;
the region catalog lives in `api.domains.taxonomy`.

Only countries and alliances can carry a preference (KER-149). Areas are still
listed -- a country's `parent_id` is its area, which the settings UI groups
countries by -- but always at `normal`, and an attempt to set a preference on
one is rejected the same way as any other unknown id.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.regions import replace_region_preferences, select_region_preferences
from api.domains.taxonomy.crud.regions import select_regions
from api.domains.taxonomy.types import RegionItem
from api.services.news import refresh_after_settings_change
from infrastructure.models.news import RegionKind
from infrastructure.models.user import RegionPreference


class UnknownRegionsError(ValueError):
    def __init__(self, unknown_ids: set[str]):
        self.unknown_ids = unknown_ids
        super().__init__(f"Unknown region ids: {sorted(unknown_ids)}")


class DuplicateRegionIdsError(ValueError):
    def __init__(self, duplicate_ids: set[str]):
        self.duplicate_ids = duplicate_ids
        super().__init__(f"Duplicate region ids: {sorted(duplicate_ids)}")


class RegionPreferenceItem(RegionItem):
    preference: RegionPreference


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
    await refresh_after_settings_change(user_id, db)
    return await list_region_preferences(user_id, db)
