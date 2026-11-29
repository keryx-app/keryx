"""Integration tests for the region-preference crud
(api/domains/users/crud/region_preferences.py) against a real Postgres (see
tests/integration/conftest.py for connection settings and cleanup).
"""

from datetime import UTC, datetime

from sqlalchemy import select

from api.domains.taxonomy.crud.regions import (
    insert_region,
)
from api.domains.users.crud.region_preferences import (
    replace_region_preferences,
    select_region_preferences,
)
from infrastructure.models.news import (
    RegionKind,
)
from infrastructure.models.user import RegionPreference, selected_regions


async def fetch_region_preference_rows(db_session, user_id) -> dict[str, str]:
    result = await db_session.execute(
        select(selected_regions.c.region_id, selected_regions.c.preference).where(
            selected_regions.c.user_id == user_id
        )
    )
    return {row.region_id: row.preference for row in result}


async def test_select_region_preferences_returns_empty_when_nothing_stored(
    db_session, test_user
):
    assert await select_region_preferences(test_user.id, db_session) == {}


async def test_replace_region_preferences_drops_normal(db_session, test_user):
    """Same convention as tag preferences: absence *is* normal, so an
    explicit `normal` is not stored (KER-149 -- nothing inherits, so it
    would carry no extra meaning)."""
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)
    eu = await insert_region("EU", RegionKind.ALLIANCE, None, db_session)
    germany = await insert_region("Germany", RegionKind.COUNTRY, None, db_session)

    await replace_region_preferences(
        test_user.id,
        {
            france.id: RegionPreference.FEWER,
            eu.id: RegionPreference.PRIORITY,
            germany.id: RegionPreference.NORMAL,
        },
        db_session,
    )

    assert await fetch_region_preference_rows(db_session, test_user.id) == {
        france.id: "fewer",
        eu.id: "priority",
    }


async def test_select_region_preferences_maps_region_id_to_enum(db_session, test_user):
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)
    await replace_region_preferences(
        test_user.id, {france.id: RegionPreference.PRIORITY}, db_session
    )

    prefs = await select_region_preferences(test_user.id, db_session)

    assert prefs == {france.id: RegionPreference.PRIORITY}
    assert isinstance(prefs[france.id], RegionPreference)


async def test_replace_region_preferences_is_a_full_replace(db_session, test_user):
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)
    germany = await insert_region("Germany", RegionKind.COUNTRY, None, db_session)
    await replace_region_preferences(
        test_user.id, {france.id: RegionPreference.FEWER}, db_session
    )

    await replace_region_preferences(
        test_user.id, {germany.id: RegionPreference.PRIORITY}, db_session
    )

    assert await fetch_region_preference_rows(db_session, test_user.id) == {
        germany.id: "priority"
    }


async def test_replace_region_preferences_sets_preferences_updated_at(
    db_session, test_user
):
    assert test_user.preferences_updated_at is None
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)

    await replace_region_preferences(
        test_user.id, {france.id: RegionPreference.FEWER}, db_session
    )

    await db_session.refresh(test_user)
    assert test_user.preferences_updated_at is not None
    drift = abs((datetime.now(UTC) - test_user.preferences_updated_at).total_seconds())
    assert drift < 5


async def test_replace_region_preferences_advances_preferences_updated_at_on_each_call(
    db_session, test_user
):
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)
    await replace_region_preferences(
        test_user.id, {france.id: RegionPreference.FEWER}, db_session
    )
    await db_session.refresh(test_user)
    first_timestamp = test_user.preferences_updated_at

    await replace_region_preferences(
        test_user.id, {france.id: RegionPreference.PRIORITY}, db_session
    )
    await db_session.refresh(test_user)

    assert test_user.preferences_updated_at >= first_timestamp
