"""Integration tests for the region catalog crud
(api/domains/taxonomy/crud/regions.py).

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so the round trip through the real
`regions` table -- including the unique-name constraint and the self-
referential `parent_id` foreign key -- is exercised for real, rather than
assumed via a mock.
"""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from api.domains.taxonomy.crud.regions import (
    insert_alliance_members,
    insert_region,
    select_region_by_id,
    select_region_by_name,
    select_regions,
)
from infrastructure.models.news import (
    RegionKind,
    alliance_memberships,
)


async def test_insert_region_creates_a_top_level_region(db_session):
    region = await insert_region("Europe", RegionKind.AREA, None, db_session)

    assert region.name == "Europe"
    assert region.kind == RegionKind.AREA
    assert region.parent_id is None


async def test_insert_region_stores_its_parent(db_session):
    parent = await insert_region("Europe", RegionKind.AREA, None, db_session)
    child = await insert_region("France", RegionKind.COUNTRY, parent.id, db_session)

    assert child.parent_id == parent.id


async def test_insert_region_rejects_duplicate_names(db_session):
    await insert_region("Europe", RegionKind.AREA, None, db_session)

    with pytest.raises(IntegrityError):
        await insert_region("Europe", RegionKind.AREA, None, db_session)


async def _memberships(db_session) -> set[tuple[str, str]]:
    result = await db_session.execute(
        select(alliance_memberships.c.alliance_id, alliance_memberships.c.country_id)
    )
    return {(row.alliance_id, row.country_id) for row in result}


async def test_insert_alliance_members_lets_a_country_join_several_alliances(
    db_session,
):
    eu = await insert_region("EU", RegionKind.ALLIANCE, None, db_session)
    nato = await insert_region("NATO", RegionKind.ALLIANCE, None, db_session)
    denmark = await insert_region("Denmark", RegionKind.COUNTRY, None, db_session)

    await insert_alliance_members(eu.id, [denmark.id], db_session)
    await insert_alliance_members(nato.id, [denmark.id], db_session)

    assert await _memberships(db_session) == {
        (eu.id, denmark.id),
        (nato.id, denmark.id),
    }


async def test_insert_alliance_members_is_idempotent(db_session):
    eu = await insert_region("EU", RegionKind.ALLIANCE, None, db_session)
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)

    await insert_alliance_members(eu.id, [france.id], db_session)
    await insert_alliance_members(eu.id, [france.id], db_session)

    assert await _memberships(db_session) == {(eu.id, france.id)}


async def test_select_regions_returns_every_region(db_session):
    await insert_region("Europe", RegionKind.AREA, None, db_session)
    await insert_region("Africa", RegionKind.AREA, None, db_session)

    regions = await select_regions(db_session)

    assert {region.name for region in regions} == {"Europe", "Africa"}


async def test_select_region_by_name_returns_none_when_missing(db_session):
    assert await select_region_by_name("Atlantis", db_session) is None


async def test_select_region_by_name_returns_the_matching_region(db_session):
    created = await insert_region("Europe", RegionKind.AREA, None, db_session)

    found = await select_region_by_name("Europe", db_session)

    assert found.id == created.id


async def test_select_region_by_id_returns_none_when_missing(db_session):
    assert await select_region_by_id("not-a-real-id", db_session) is None


async def test_select_region_by_id_returns_the_matching_region(db_session):
    created = await insert_region("Europe", RegionKind.AREA, None, db_session)

    found = await select_region_by_id(created.id, db_session)

    assert found.name == "Europe"
