"""Integration tests for the region catalog crud functions
(api/crud/regions.py).

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so the round trip through the real
`regions` table -- including the unique-name constraint and the
self-referential `parent_id` foreign key -- is exercised for real, rather
than assumed via a mock.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
)
from api.crud.regions import (
    insert_alliance_members,
    insert_region,
    link_regions_to_news_entry,
    replace_region_preferences,
    select_region_by_id,
    select_region_by_name,
    select_region_preferences,
    select_regions,
)
from infrastructure.models.news import (
    FeedType,
    NewsEntryModel,
    RegionKind,
    RegionRole,
    alliance_memberships,
    news_entry_regions,
)
from infrastructure.models.user import RegionPreference, selected_regions


@pytest.fixture
async def feed_id(db_session) -> str:
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    return source.id


async def _make_news_entry(db_session, feed_id: str, external_id: str) -> str:
    """Persists one news entry and returns its id -- Task 1's tests link
    regions to it."""
    await insert_news_entries(
        [
            NewsItem(
                title="A News Title",
                link=f"https://example.com/{external_id}",
                pub_date=datetime(2024, 1, 1, tzinfo=UTC),
                external_id=external_id,
            )
        ],
        feed_id,
        db_session,
    )
    result = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.external_id == external_id)
    )
    return result.scalar_one()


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


async def test_link_regions_to_news_entry_creates_rows_with_roles(db_session, feed_id):
    entry_id = await _make_news_entry(db_session, feed_id, "ext-link-1")
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)
    eu = await insert_region("EU", RegionKind.ALLIANCE, None, db_session)

    await link_regions_to_news_entry(
        entry_id,
        {france.id: RegionRole.SUBJECT, eu.id: RegionRole.MENTIONED},
        db_session,
    )

    rows = (
        await db_session.execute(
            select(news_entry_regions.c.region_id, news_entry_regions.c.role).where(
                news_entry_regions.c.news_entry_id == entry_id
            )
        )
    ).all()
    role_by_region_id = dict(rows)
    assert role_by_region_id == {
        france.id: RegionRole.SUBJECT,
        eu.id: RegionRole.MENTIONED,
    }


async def test_link_regions_to_news_entry_is_idempotent(db_session, feed_id):
    entry_id = await _make_news_entry(db_session, feed_id, "ext-link-2")
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)

    await link_regions_to_news_entry(
        entry_id, {france.id: RegionRole.SUBJECT}, db_session
    )
    await link_regions_to_news_entry(
        entry_id, {france.id: RegionRole.SUBJECT}, db_session
    )

    count = (
        await db_session.execute(
            select(func.count())
            .select_from(news_entry_regions)
            .where(news_entry_regions.c.news_entry_id == entry_id)
        )
    ).scalar_one()
    assert count == 1


async def test_link_regions_to_news_entry_does_nothing_for_empty_input(
    db_session, feed_id
):
    entry_id = await _make_news_entry(db_session, feed_id, "ext-link-3")

    await link_regions_to_news_entry(entry_id, {}, db_session)

    count = (
        await db_session.execute(
            select(func.count())
            .select_from(news_entry_regions)
            .where(news_entry_regions.c.news_entry_id == entry_id)
        )
    ).scalar_one()
    assert count == 0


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
