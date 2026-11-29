"""Integration tests for the `regions` / `news_entry_regions` /
`selected_regions` tables and the `Region` model (see
infrastructure/alembic/versions/f81aa7638e24_add_region_tables.py and
infrastructure/models/news.py / infrastructure/models/user.py).

Runs against the real test Postgres database (see
tests/integration/conftest.py).
"""

import uuid
from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text

from api.domains.news.crud.entries import insert_news_entries
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from infrastructure.models.news import (
    FeedType,
    NewsEntryModel,
    Region,
    RegionKind,
    RegionRole,
    news_entry_regions,
)
from infrastructure.models.user import RegionPreference, User, selected_regions

_DOWN_REVISION = "31f60e7aff98"  # the revision immediately before this migration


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


@pytest.fixture
async def entry_id(db_session, feed_id) -> str:
    await insert_news_entries(
        [
            NewsItem(
                title="Greenland truth commission opens",
                link="https://example.com/greenland-truth-commission",
                pub_date=datetime(2026, 9, 20, 10, 0, tzinfo=UTC),
                external_id="ext-greenland",
            )
        ],
        feed_id,
        db_session,
    )
    result = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.external_id == "ext-greenland")
    )
    return result.scalar_one()


@pytest.fixture
async def user_id(db_session):
    user = User(
        email=f"region-user-{uuid.uuid4()}@example.com",
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user.id


async def test_region_stores_kind_and_self_referential_parent(db_session):
    europe = Region(name="Europe", kind=RegionKind.AREA, parent_id=None)
    db_session.add(europe)
    await db_session.commit()
    await db_session.refresh(europe)

    denmark = Region(name="Denmark", kind=RegionKind.COUNTRY, parent_id=europe.id)
    db_session.add(denmark)
    await db_session.commit()
    await db_session.refresh(denmark)

    assert denmark.kind == RegionKind.COUNTRY
    assert denmark.parent_id == europe.id


async def test_news_entry_regions_stores_role(db_session, entry_id):
    region = Region(name="France", kind=RegionKind.COUNTRY, parent_id=None)
    db_session.add(region)
    await db_session.commit()
    await db_session.refresh(region)

    await db_session.execute(
        news_entry_regions.insert().values(
            news_entry_id=entry_id, region_id=region.id, role=RegionRole.SUBJECT
        )
    )
    await db_session.commit()

    result = await db_session.execute(
        select(news_entry_regions.c.role).where(
            news_entry_regions.c.news_entry_id == entry_id,
            news_entry_regions.c.region_id == region.id,
        )
    )
    assert result.scalar_one() == RegionRole.SUBJECT.value


async def test_selected_regions_preference_defaults_to_normal(db_session, user_id):
    region = Region(name="Greece", kind=RegionKind.COUNTRY, parent_id=None)
    db_session.add(region)
    await db_session.commit()
    await db_session.refresh(region)

    await db_session.execute(
        selected_regions.insert().values(region_id=region.id, user_id=user_id)
    )
    await db_session.commit()

    result = await db_session.execute(
        select(selected_regions.c.preference).where(
            selected_regions.c.region_id == region.id,
            selected_regions.c.user_id == user_id,
        )
    )
    assert result.scalar_one() == RegionPreference.NORMAL.value


def _alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _regclass(db_session, name: str):
    result = await db_session.execute(text("SELECT to_regclass(:name)"), {"name": name})
    return result.scalar()


async def test_migration_drops_and_recreates_the_new_tables(db_session):
    """Downgrading past this migration removes `regions`,
    `news_entry_regions`, and `selected_regions`; upgrading back re-adds all
    three.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left without these tables, which
    breaks every later test until `alembic upgrade head` is re-run.
    """
    config = _alembic_config()
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        assert await _regclass(db_session, "news_entry_regions") is None
        assert await _regclass(db_session, "selected_regions") is None
        assert await _regclass(db_session, "regions") is None

        command.upgrade(config, "head")
        await db_session.rollback()
        assert await _regclass(db_session, "regions") is not None
        assert await _regclass(db_session, "news_entry_regions") is not None
        assert await _regclass(db_session, "selected_regions") is not None
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
