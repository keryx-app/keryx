"""Integration tests for the migration that drops the `votes` table
(infrastructure/alembic/versions/d8e2f4a6b1c3_drop_votes_table.py).

Runs against the real test Postgres database. The downgrade must recreate
the table, its unique constraint and the `votetype` enum exactly as
af38c76ca583 created them, because the url-dedup migration test downgrades
through it and inserts votes.
"""

from alembic import command
from alembic.config import Config
from sqlalchemy import text

_DOWN_REVISION = "c3a7e1f9b5d2"  # the revision immediately before this migration


def _alembic_config() -> Config:
    """Builds the Alembic config without loading alembic.ini as a file, so
    fileConfig() doesn't disable unrelated loggers. Assumes the test
    process's cwd is `backend/`, true for every way this repo runs pytest."""
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _regclass(db_session, name: str):
    result = await db_session.execute(text("SELECT to_regclass(:name)"), {"name": name})
    return result.scalar()


async def _enum_type_exists(db_session, name: str) -> bool:
    result = await db_session.execute(
        text("SELECT count(*) FROM pg_type WHERE typname = :name"), {"name": name}
    )
    return result.scalar_one() > 0


async def test_votes_table_and_enum_are_gone_at_head(db_session):
    assert await _regclass(db_session, "votes") is None
    assert not await _enum_type_exists(db_session, "votetype")


async def test_downgrade_recreates_votes_and_upgrade_drops_it_again(db_session):
    """NOTE: if this test fails between the downgrade and the final upgrade
    in the `finally` block, the test DB is left at the previous revision
    until `alembic upgrade head` (or `just test-db-setup`) is re-run."""
    config = _alembic_config()
    await db_session.rollback()  # release any read locks before DDL
    command.downgrade(config, _DOWN_REVISION)
    try:
        await db_session.rollback()
        assert await _regclass(db_session, "votes") is not None
        assert await _regclass(db_session, "uq_votes_user_id_news_entry_id") is not None
        assert await _enum_type_exists(db_session, "votetype")

        command.upgrade(config, "head")
        await db_session.rollback()
        assert await _regclass(db_session, "votes") is None
        assert not await _enum_type_exists(db_session, "votetype")
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
