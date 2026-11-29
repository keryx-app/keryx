"""Integration tests for the KER-149 migration
(infrastructure/alembic/versions/f68c4cd627c9_make_regions_independent_countries_and_alliances.py).

Runs against the real test Postgres (see tests/integration/conftest.py).
Each test downgrades to the previous revision, inserts a pre-KER-149
catalog with raw SQL (its `regionkind` values -- `bloc`, `broad_region`,
`global` -- no longer exist on `RegionKind`), then migrates.

NOTE: if a test fails between the downgrade and the upgrade in its
`finally` block, the test DB is left a revision behind and later tests
break. Recover with `uv run alembic upgrade head`.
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
from infrastructure.models.news import FeedType, NewsEntryModel
from infrastructure.models.user import User

_DOWN_REVISION = "b7d3e9a1c2f4"  # revision immediately before this migration


def _alembic_config() -> Config:
    """See the identical helper in
    test_add_classification_status_to_news_entries.py for why this builds
    Config() by hand instead of loading alembic.ini."""
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


@pytest.fixture
async def entry_id(db_session) -> str:
    source = await insert_news_source("Test Source", False, db_session)
    feed = await insert_news_feed(
        "Reuters", "https://example.com/feed.xml", FeedType.RSS, source.id, db_session
    )
    await insert_news_entries(
        [
            NewsItem(
                title="EU fines a French company",
                link="https://example.com/eu-fine",
                pub_date=datetime(2026, 10, 1, tzinfo=UTC),
                external_id="ext-ker-149",
            )
        ],
        feed.id,
        db_session,
    )
    result = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.external_id == "ext-ker-149")
    )
    return result.scalar_one()


@pytest.fixture
async def user_id(db_session):
    user = User(
        email=f"ker-149-{uuid.uuid4()}@example.com",
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user.id


async def _execute(db_session, sql: str, **params) -> None:
    await db_session.execute(text(sql), params)
    await db_session.commit()


async def _add_region(db_session, name: str, kind: str, parent: str | None) -> str:
    region_id = str(uuid.uuid4())
    await _execute(
        db_session,
        "INSERT INTO regions (id, name, kind, parent_id) "
        "VALUES (:id, :name, :kind, :parent)",
        id=region_id,
        name=name,
        kind=kind,
        parent=parent,
    )
    return region_id


async def _seed_pre_ker_149_catalog(db_session) -> dict[str, str]:
    """The KER-148 shape: Europe (broad region) holding the EU and Nordics
    blocs, EU members under the EU, Norway directly under Europe, and the
    standalone Global region."""
    ids = {"Europe": await _add_region(db_session, "Europe", "broad_region", None)}
    ids["Global"] = await _add_region(db_session, "Global", "global", None)
    ids["EU"] = await _add_region(db_session, "EU", "bloc", ids["Europe"])
    ids["Nordics"] = await _add_region(db_session, "Nordics", "bloc", ids["Europe"])
    for name in ("Denmark", "France"):
        ids[name] = await _add_region(db_session, name, "country", ids["EU"])
    ids["Norway"] = await _add_region(db_session, "Norway", "country", ids["Europe"])
    return ids


async def _rows(db_session, sql: str) -> set[tuple]:
    await db_session.rollback()
    result = await db_session.execute(text(sql))
    return {tuple(row) for row in result}


_REGIONS = (
    "SELECT r.name, r.kind::text, p.name FROM regions AS r "
    "LEFT JOIN regions AS p ON p.id = r.parent_id"
)
_MEMBERSHIPS = (
    "SELECT a.name, c.name FROM alliance_memberships AS m "
    "JOIN regions AS a ON a.id = m.alliance_id "
    "JOIN regions AS c ON c.id = m.country_id"
)


async def test_upgrade_makes_regions_independent(db_session, entry_id, user_id):
    config = _alembic_config()
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        ids = await _seed_pre_ker_149_catalog(db_session)
        for name, role in (
            ("France", "involved"),
            ("EU", "subject"),
            ("Europe", "mentioned"),
            ("Global", "mentioned"),
        ):
            await _execute(
                db_session,
                "INSERT INTO news_entry_regions (news_entry_id, region_id, role) "
                "VALUES (:entry, :region, :role)",
                entry=entry_id,
                region=ids[name],
                role=role,
            )
        for name, preference in (
            ("Europe", "priority"),
            ("France", "normal"),
            ("Denmark", "fewer"),
            ("EU", "priority"),
            ("Nordics", "priority"),
        ):
            await _execute(
                db_session,
                "INSERT INTO selected_regions (region_id, user_id, preference) "
                "VALUES (:region, :user, :preference)",
                region=ids[name],
                user=user_id,
                preference=preference,
            )

        command.upgrade(config, "head")

        assert await _rows(db_session, _REGIONS) == {
            ("Europe", "area", None),
            ("EU", "alliance", None),
            ("NATO", "alliance", None),
            ("Denmark", "country", "Europe"),
            ("France", "country", "Europe"),
            ("Norway", "country", "Europe"),
        }
        assert await _rows(db_session, _MEMBERSHIPS) == {
            ("EU", "Denmark"),
            ("EU", "France"),
            ("NATO", "Denmark"),
            ("NATO", "France"),
            ("NATO", "Norway"),
        }
        # Only the country tag survives: area, Global and old-rule alliance
        # tags are gone.
        assert await _rows(
            db_session,
            "SELECT r.name, t.role::text FROM news_entry_regions AS t "
            "JOIN regions AS r ON r.id = t.region_id",
        ) == {("France", "involved")}
        # Area preferences and explicit normal rows are gone.
        assert await _rows(
            db_session,
            "SELECT r.name, s.preference::text FROM selected_regions AS s "
            "JOIN regions AS r ON r.id = s.region_id",
        ) == {("Denmark", "fewer"), ("EU", "priority")}
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")


async def test_upgrade_on_an_unseeded_catalog_adds_no_regions(db_session):
    """Migrations run before the seed script on a fresh database; NATO and
    the memberships then come from scripts/data/regions.json."""
    config = _alembic_config()
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        command.upgrade(config, "head")

        assert await _rows(db_session, _REGIONS) == set()
        assert await _rows(db_session, _MEMBERSHIPS) == set()
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")


async def test_downgrade_restores_the_tree(db_session):
    config = _alembic_config()
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        await _seed_pre_ker_149_catalog(db_session)
        command.upgrade(config, "head")
        await db_session.rollback()

        command.downgrade(config, _DOWN_REVISION)

        assert await _rows(db_session, _REGIONS) == {
            ("Europe", "broad_region", None),
            ("Global", "global", None),
            ("EU", "bloc", "Europe"),
            ("Nordics", "bloc", "Europe"),
            ("Denmark", "country", "EU"),
            ("France", "country", "EU"),
            ("Norway", "country", "Europe"),
        }
        assert (
            await _rows(db_session, "SELECT to_regclass('alliance_memberships')")
        ) == {(None,)}
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
