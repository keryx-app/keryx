"""Legacy: linking regions to news entries (KER-139). Moves to the news domain
in KER-253; the region catalog lives in `api.domains.taxonomy` and region
preferences in `api.domains.users`."""

import logging

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import (
    RegionRole,
    news_entry_regions,
)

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
