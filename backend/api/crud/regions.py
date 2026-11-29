"""Legacy: region queries tied to other domains -- linking regions to news
entries (KER-139, moves to news in KER-253) and each user's region preferences
(KER-141, moves to users in KER-252). The region catalog itself lives in
`api.domains.taxonomy.crud.regions`."""

import logging
import uuid

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import (
    RegionRole,
    news_entry_regions,
)
from infrastructure.models.user import RegionPreference, User, selected_regions

logger = logging.getLogger(__name__)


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
    same convention as `replace_user_tag_preferences` (api/crud/users.py).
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
