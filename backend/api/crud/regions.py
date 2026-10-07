"""CRUD functions for the `regions` catalog and each user's region
preferences.

Regions are a fixed, script-seeded taxonomy (KER-138) -- there is no
update/delete for the catalog itself, only the reads, the single insert the
seed script (scripts/seed_regions.py) needs, `link_regions_to_news_entry`
(KER-139), which persists the LLM's region tags, and
`select_region_preferences`/`replace_region_preferences` (KER-141), which
read and write each user's `selected_regions` row per region.
"""

import logging
import uuid

from pydantic import BaseModel
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import (
    Region,
    RegionKind,
    RegionRole,
    news_entry_regions,
)
from infrastructure.models.user import RegionPreference, User, selected_regions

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


async def select_region_preferences(
    user_id: uuid.UUID, db: AsyncSession
) -> dict[str, RegionPreference]:
    """{region_id: preference} for the user's stored rows.

    Any of `fewer`/`normal`/`priority` may be stored (see
    `replace_region_preferences`) -- a region missing from the result (no
    row at all) is the one that inherits.
    """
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
    transaction, with every entry in `preferences` persisted -- including
    an explicit `normal`.

    Unlike `replace_user_tag_preferences` (api/crud/users.py), which drops
    `normal` because tags are flat, regions are hierarchical:
    `_build_region_weight_expression` (api/crud/news_scoring.py) resolves a
    region's preference via `coalesce(pref_self, pref_parent,
    pref_grandparent)`, so a *missing* row means "inherit from the nearest
    ancestor with an explicit setting," not "neutral." Persisting an
    explicit `normal` row is therefore the only way a user can override an
    inherited `fewer`/`priority` from a parent bloc/broad-region back to
    neutral for one specific region -- dropping it here, as the tag
    convention does, would silently discard that override and leave the
    region still inheriting its ancestor's setting.

    A region simply absent from `preferences` (never mentioned in the
    request) still has no row and still inherits, same as before -- this
    only changes what happens to a region that *is* in the dict with an
    explicit `normal` value.

    Also stamps `User.preferences_updated_at` to now, unconditionally --
    same convention as `replace_user_tag_preferences`: region preferences
    feed `region_weight` just like tag preferences feed `tag_weight`, so a
    region-only change must still mark the user's summary digest stale
    (api.services.summaries).
    """
    await db.execute(
        delete(selected_regions).where(selected_regions.c.user_id == user_id)
    )
    rows = [
        {"user_id": user_id, "region_id": region_id, "preference": preference}
        for region_id, preference in preferences.items()
    ]
    if rows:
        await db.execute(insert(selected_regions), rows)
    await db.execute(
        update(User).where(User.id == user_id).values(preferences_updated_at=func.now())
    )
    await db.commit()
