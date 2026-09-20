"""Integration tests for the `summaries` table and the `Summary` model (see
infrastructure/alembic/versions/48e92000b1c2_add_summaries_table.py and
infrastructure/models/summary.py).

Runs against the real test Postgres database (see
tests/integration/conftest.py). `summaries` is not cleared by the shared
`db_session` fixture, so every test here deletes its own rows.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select, text
from sqlalchemy.exc import DataError

from infrastructure.models.summary import Summary, SummaryStatus
from infrastructure.models.user import User

_DOWN_REVISION = "7571f6de6b8d"  # the revision immediately before this migration


@pytest.fixture
async def user_id(db_session):
    user = User(
        email=f"summary-owner-{uuid.uuid4()}@example.com",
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
    await db_session.execute(delete(Summary).where(Summary.user_id == created_user_id))
    await db_session.execute(delete(User).where(User.id == created_user_id))
    await db_session.commit()


async def test_summary_defaults_to_pending_with_generated_id(db_session, user_id):
    now = datetime(2026, 9, 20, 12, 0, tzinfo=UTC)
    summary = Summary(
        user_id=user_id,
        window_start=now - timedelta(hours=12),
        window_end=now,
    )
    db_session.add(summary)
    await db_session.commit()
    await db_session.refresh(summary)

    assert summary.id is not None
    assert summary.status == SummaryStatus.PENDING
    assert summary.model is None
    assert summary.error is None
    assert summary.completed_at is None
    assert isinstance(summary.created_at, datetime)
    assert summary.created_at.tzinfo is not None


async def test_summary_can_be_completed(db_session, user_id):
    now = datetime(2026, 9, 20, 12, 0, tzinfo=UTC)
    summary = Summary(
        user_id=user_id,
        window_start=now - timedelta(hours=12),
        window_end=now,
    )
    db_session.add(summary)
    await db_session.commit()

    summary.status = SummaryStatus.COMPLETED
    summary.model = "claude-sonnet-4-5"
    summary.completed_at = now
    await db_session.commit()
    await db_session.refresh(summary)

    assert summary.status == SummaryStatus.COMPLETED
    assert summary.model == "claude-sonnet-4-5"
    assert summary.completed_at == now


async def test_summary_can_be_failed_with_an_error(db_session, user_id):
    now = datetime(2026, 9, 20, 12, 0, tzinfo=UTC)
    summary = Summary(
        user_id=user_id,
        window_start=now - timedelta(hours=12),
        window_end=now,
    )
    db_session.add(summary)
    await db_session.commit()

    summary.status = SummaryStatus.FAILED
    summary.error = "Anthropic API timed out"
    await db_session.commit()
    await db_session.refresh(summary)

    assert summary.status == SummaryStatus.FAILED
    assert summary.error == "Anthropic API timed out"


async def test_deleting_the_user_cascades_to_their_summaries(db_session, user_id):
    now = datetime(2026, 9, 20, 12, 0, tzinfo=UTC)
    summary = Summary(
        user_id=user_id,
        window_start=now - timedelta(hours=12),
        window_end=now,
    )
    db_session.add(summary)
    await db_session.commit()
    summary_id = summary.id

    await db_session.execute(delete(User).where(User.id == user_id))
    await db_session.commit()

    remaining = await db_session.execute(
        select(Summary).where(Summary.id == summary_id)
    )
    assert remaining.first() is None


async def test_summary_status_column_rejects_unknown_values(db_session, user_id):
    now = datetime(2026, 9, 20, 12, 0, tzinfo=UTC)
    with pytest.raises(DataError):
        await db_session.execute(
            text(
                "INSERT INTO summaries (id, user_id, status, window_start, "
                "window_end) VALUES (:id, :user_id, 'not-a-real-status', "
                ":start, :end)"
            ),
            {
                "id": str(uuid.uuid4()),
                "user_id": user_id,
                "start": now - timedelta(hours=12),
                "end": now,
            },
        )
        await db_session.commit()
    await db_session.rollback()


def _alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _regclass(db_session, name: str):
    result = await db_session.execute(text("SELECT to_regclass(:name)"), {"name": name})
    return result.scalar()


async def test_migration_drops_and_recreates_summaries_table(db_session, user_id):
    """Downgrading past this migration removes the `summaries` table;
    upgrading back re-adds it so summaries insert again.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left without the `summaries` table,
    which breaks every later test until `alembic upgrade head` is re-run.
    """
    config = _alembic_config()
    # The `user_id` fixture's db_session.refresh() left this session's
    # transaction open with a shared lock on `users` -- DROP TABLE
    # summaries (run by the synchronous alembic command below, on its own
    # connection) needs to lock `users` too, since `summaries.user_id` has
    # a foreign key to it, and would otherwise block forever waiting for
    # this same test's own session to close it, which only happens once
    # the test function returns. Roll back first to release it.
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        assert await _regclass(db_session, "summaries") is None

        command.upgrade(config, "head")
        await db_session.rollback()
        assert await _regclass(db_session, "summaries") is not None
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
