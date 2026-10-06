"""Seed the database with the initial region catalog."""

import asyncio
import json
import logging
from pathlib import Path

from api.database import SessionLocal
from api.services.regions import list_regions, register_region
from infrastructure.models.news import RegionKind

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

REGIONS_FILE = Path(__file__).parent / "data" / "regions.json"


def load_regions() -> list[dict]:
    with REGIONS_FILE.open() as f:
        return json.load(f)


async def seed_regions() -> None:
    """Creates every region in REGIONS_FILE that doesn't already exist by
    name.

    REGIONS_FILE must list each region after its parent (broad regions and
    Global first, with `parent: null`, then the EU bloc, then countries) --
    this function resolves `parent` by name against regions already seen
    this run or already in the database, and raises if a parent hasn't been
    seen yet, rather than silently inserting a root node.

    Re-running this script only adds regions missing by name; it never
    updates the `kind` or `parent` of a region that already exists, so
    correcting an already-seeded region needs a manual fix (a direct DB
    update or a one-off script), not just editing REGIONS_FILE and
    re-running.
    """
    regions = load_regions()

    async with SessionLocal() as db:
        existing_regions = await list_regions(db)
        region_ids_by_name = {region.name: region.id for region in existing_regions}
        existing_names = set(region_ids_by_name)

        for region_data in regions:
            name = region_data["name"]
            kind = RegionKind(region_data["kind"])
            parent_name = region_data["parent"]

            parent_id = None
            if parent_name is not None:
                if parent_name not in region_ids_by_name:
                    raise ValueError(
                        f"Region {name!r} references parent {parent_name!r}, "
                        "which hasn't been seeded yet -- check the ordering "
                        "in scripts/data/regions.json"
                    )
                parent_id = region_ids_by_name[parent_name]

            if name in existing_names:
                logger.info("Skipping existing region: %s", name)
                continue

            region = await register_region(name, kind, parent_id, db)
            region_ids_by_name[name] = region.id
            existing_names.add(name)
            logger.info("Created region: %s (%s)", name, kind.value)


def main() -> None:
    asyncio.run(seed_regions())


if __name__ == "__main__":
    main()
