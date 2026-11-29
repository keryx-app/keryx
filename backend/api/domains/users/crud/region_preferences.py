"""Queries for `selected_regions`: each user's region preferences (KER-141)."""

import uuid

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.user import RegionPreference, User, selected_regions


async def select_region_preferences(
    user_id: uuid.UUID, db: AsyncSession
) -> dict[str, RegionPreference]:
    """{region_id: preference} for the user's stored rows. Only `fewer` and
    `priority` are stored (see `replace_region_preferences`); a region
    missing from the result is `normal`."""
    stmt = select(selected_regions.c.region_id, selected_regions.c.preference).where(
        selected_regions.c.user_id == user_id
    )
    result = await db.execute(stmt)
    return {row.region_id: RegionPreference(row.preference) for row in result}


async def replace_region_preferences(
    user_id: uuid.UUID,
    preferences: dict[str, RegionPreference],
    db: AsyncSession,
) -> None:
    """Replaces every stored region-preference row for the user in one
    transaction.

    `normal` entries are dropped rather than stored -- absence *is* normal,
    same convention as `replace_user_tag_preferences` (crud/users.py).
    Region preferences don't inherit (KER-149), so a missing row always
    means neutral and an explicit `normal` would carry no extra meaning.

    Also stamps `User.preferences_updated_at` to now, unconditionally --
    same convention as `replace_user_tag_preferences`: it records when the
    reader last changed feed preferences, region-only changes included.
    Nothing reads it since the on-demand summary's staleness check was
    removed in KER-183.
    """
    await db.execute(
        delete(selected_regions).where(selected_regions.c.user_id == user_id)
    )
    rows = [
        {"user_id": user_id, "region_id": region_id, "preference": preference}
        for region_id, preference in preferences.items()
        if preference != RegionPreference.NORMAL
    ]
    if rows:
        await db.execute(insert(selected_regions), rows)
    await db.execute(
        update(User).where(User.id == user_id).values(preferences_updated_at=func.now())
    )
    await db.commit()
