"""Integration tests for the KER-148 data migration
(infrastructure/alembic/versions/b7d3e9a1c2f4_move_nordic_countries_under_eu_and_europe.py).

Runs against the real test Postgres (see tests/integration/conftest.py).
The migration only changes data and the schema is the same on both sides,
so each test downgrades first, inserts the pre-KER-148 catalog with raw
SQL, then runs the migration up to its own revision. Raw SQL rather than
the ORM because the `regionkind` values at that revision (`bloc`,
`broad_region`) no longer exist on `RegionKind` after KER-149.

NOTE: if a test fails between the downgrade and the upgrade in its
`finally` block, the test DB is left a revision behind and later tests
break. Recover with `uv run alembic upgrade head`.
"""

from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import text

_DOWN_REVISION = "f81aa7638e24"  # revision immediately before this migration
_REVISION = "b7d3e9a1c2f4"  # this migration

_EU_MEMBERS = {"Denmark", "Sweden", "Finland"}
_NON_EU_NORDICS = {"Norway", "Iceland", "Greenland"}


def _alembic_config() -> Config:
    """See the identical helper in
    test_add_classification_status_to_news_entries.py for why this builds
    Config() by hand instead of loading alembic.ini."""
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _add_region(
    db_session, name: str, kind: str, parent_id: str | None = None
) -> str:
    region_id = str(uuid4())
    await db_session.execute(
        text(
            "INSERT INTO regions (id, name, kind, parent_id) "
            "VALUES (:id, :name, :kind, :parent_id)"
        ),
        {"id": region_id, "name": name, "kind": kind, "parent_id": parent_id},
    )
    await db_session.commit()
    return region_id


async def _seed_pre_ker_148_catalog(db_session, *, with_eu: bool = True) -> None:
    """The old shape: all six Nordic countries under the Nordics bloc.
    Germany under the EU is a control row the migration must not touch."""
    europe = await _add_region(db_session, "Europe", "broad_region")
    nordics = await _add_region(db_session, "Nordics", "bloc", europe)
    for name in sorted(_EU_MEMBERS | _NON_EU_NORDICS):
        await _add_region(db_session, name, "country", nordics)
    if with_eu:
        eu = await _add_region(db_session, "EU", "bloc", europe)
        await _add_region(db_session, "Germany", "country", eu)
    # End the transaction the last refresh opened so it doesn't hold a lock
    # on `regions` while Alembic runs on its own connection.
    await db_session.commit()


async def _parent_names(db_session) -> dict[str, str | None]:
    """Every region's name -> its parent's name (None for a root)."""
    await db_session.rollback()
    result = await db_session.execute(
        text(
            "SELECT child.name AS name, parent.name AS parent_name "
            "FROM regions AS child "
            "LEFT JOIN regions AS parent ON parent.id = child.parent_id"
        )
    )
    return {row.name: row.parent_name for row in result}


async def test_upgrade_moves_nordic_countries_under_eu_and_europe(db_session):
    config = _alembic_config()
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        await _seed_pre_ker_148_catalog(db_session)

        command.upgrade(config, _REVISION)

        parents = await _parent_names(db_session)
        for name in _EU_MEMBERS:
            assert parents[name] == "EU", name
        for name in _NON_EU_NORDICS:
            assert parents[name] == "Europe", name
        assert "Nordics" not in parents.values()  # Nordics has no children
        assert parents["Nordics"] == "Europe"
        assert parents["Germany"] == "EU"
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")


async def test_downgrade_moves_nordic_countries_back_under_nordics(db_session):
    config = _alembic_config()
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        await _seed_pre_ker_148_catalog(db_session)
        command.upgrade(config, _REVISION)
        await db_session.rollback()

        command.downgrade(config, _DOWN_REVISION)

        parents = await _parent_names(db_session)
        for name in _EU_MEMBERS | _NON_EU_NORDICS:
            assert parents[name] == "Nordics", name
        assert parents["Germany"] == "EU"
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")


async def test_upgrade_leaves_countries_alone_when_new_parent_is_missing(
    db_session,
):
    """A partly seeded database with no EU row: the migration must not set
    Denmark/Sweden/Finland's parent to NULL, which would make them roots."""
    config = _alembic_config()
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        await _seed_pre_ker_148_catalog(db_session, with_eu=False)

        command.upgrade(config, _REVISION)

        parents = await _parent_names(db_session)
        for name in _EU_MEMBERS:
            assert parents[name] == "Nordics", name
        for name in _NON_EU_NORDICS:
            assert parents[name] == "Europe", name
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
