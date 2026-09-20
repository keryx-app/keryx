"""Integration tests for the `users.last_seen_at` and
`users.preferences_updated_at` columns (see
infrastructure/alembic/versions/7571f6de6b8d_add_last_seen_at_and_preferences_updated_at_to_users.py
and infrastructure/models/user.py).

Runs against the real test Postgres database (see
tests/integration/conftest.py) rather than mocking the DB, consistent with
every other test in this suite.
"""

import uuid
from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, text

from infrastructure.models.user import User

_DOWN_REVISION = "365261119bda"  # the revision immediately before this migration


@pytest.fixture
async def user_id(db_session):
    user = User(
        email=f"last-seen-{uuid.uuid4()}@example.com",
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    created_user_id = user.id
    yield created_user_id
    # Uses the captured value, not `user.id` -- a test that rolls back the
    # session (test_migration_drops_and_readds_the_two_columns does, to
    # release its lock before running DDL) expires `user`, and re-touching
    # its `.id` attribute here would trigger a synchronous lazy-refresh that
    # fails with MissingGreenlet in this async context.
    await db_session.execute(delete(User).where(User.id == created_user_id))
    await db_session.commit()


async def test_new_user_has_both_columns_null_by_default(db_session, user_id):
    result = await db_session.execute(User.__table__.select().where(User.id == user_id))
    row = result.fetchone()

    assert row.last_seen_at is None
    assert row.preferences_updated_at is None


async def test_last_seen_at_can_be_set_and_read_back(db_session, user_id):
    now = datetime(2026, 9, 20, 12, 0, tzinfo=UTC)
    await db_session.execute(
        User.__table__.update().where(User.id == user_id).values(last_seen_at=now)
    )
    await db_session.commit()

    result = await db_session.execute(User.__table__.select().where(User.id == user_id))
    row = result.fetchone()

    assert row.last_seen_at == now


def _alembic_config() -> Config:
    """Builds the Alembic config without loading alembic.ini as a file --
    see the identical helper in test_add_bookmarks_table.py (avoids
    fileConfig() disabling unrelated loggers). Assumes the test process's
    cwd is `backend/`, true for every way this repo runs pytest."""
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _column_names(db_session, table_name: str) -> set[str]:
    result = await db_session.execute(
        text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = :table_name"
        ),
        {"table_name": table_name},
    )
    return {row[0] for row in result}


async def test_migration_drops_and_readds_the_two_columns(db_session, user_id):
    """Downgrading past this migration removes both columns; upgrading back
    re-adds them.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left without these columns, which
    breaks every later test until `alembic upgrade head` is re-run.
    """
    config = _alembic_config()
    # The `user_id` fixture's db_session.refresh() left this session's
    # transaction open with a shared lock on `users` -- ALTER TABLE users
    # (run by the synchronous alembic command below, on its own connection)
    # needs an exclusive lock and would otherwise block forever waiting for
    # this same test's own session to close it, which only happens once the
    # test function returns. Roll back first to release it.
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        columns = await _column_names(db_session, "users")
        assert "last_seen_at" not in columns
        assert "preferences_updated_at" not in columns

        command.upgrade(config, "head")
        await db_session.rollback()
        columns = await _column_names(db_session, "users")
        assert "last_seen_at" in columns
        assert "preferences_updated_at" in columns
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
