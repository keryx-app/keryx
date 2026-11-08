"""Integration tests for `summaries.kind` (see
infrastructure/alembic/versions/e3a7c91d4b26_add_kind_to_summaries.py and
infrastructure/models/summary.py).

Runs against the real test Postgres database (see
tests/integration/conftest.py). `summaries` is not cleared by the shared
`db_session` fixture, so every test here deletes its own rows.
"""

import uuid
from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, text
from sqlalchemy.exc import DataError

from infrastructure.models.summary import Summary, SummaryKind
from infrastructure.models.user import User

_DOWN_REVISION = "c4d8a1f2b3e5"  # the revision immediately before this migration

_WINDOW_START = datetime(2026, 11, 8, 0, 0, tzinfo=UTC)
_WINDOW_END = datetime(2026, 11, 8, 12, 0, tzinfo=UTC)


@pytest.fixture
async def user_id(db_session):
    user = User(
        email=f"summary-kind-{uuid.uuid4()}@example.com",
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
    await db_session.rollback()
    await db_session.execute(delete(Summary).where(Summary.user_id == created_user_id))
    await db_session.execute(delete(User).where(User.id == created_user_id))
    await db_session.commit()


async def test_summary_kind_defaults_to_on_demand(db_session, user_id):
    summary = Summary(
        user_id=user_id, window_start=_WINDOW_START, window_end=_WINDOW_END
    )
    db_session.add(summary)
    await db_session.commit()
    await db_session.refresh(summary)

    assert summary.kind == SummaryKind.ON_DEMAND


async def test_summary_kind_defaults_to_on_demand_at_the_database_level(
    db_session, user_id
):
    """Raw INSERTs without `kind` (as every pre-migration row effectively
    was) get `on_demand` from the server default."""
    summary_id = str(uuid.uuid4())
    await db_session.execute(
        text(
            "INSERT INTO summaries (id, user_id, window_start, window_end) "
            "VALUES (:id, :user_id, :window_start, :window_end)"
        ),
        {
            "id": summary_id,
            "user_id": user_id,
            "window_start": _WINDOW_START,
            "window_end": _WINDOW_END,
        },
    )
    await db_session.commit()

    kind = (
        await db_session.execute(
            text("SELECT kind FROM summaries WHERE id = :id"), {"id": summary_id}
        )
    ).scalar_one()
    assert kind == "on_demand"


async def test_summary_can_be_a_newsletter(db_session, user_id):
    summary = Summary(
        user_id=user_id,
        kind=SummaryKind.NEWSLETTER,
        window_start=_WINDOW_START,
        window_end=_WINDOW_END,
    )
    db_session.add(summary)
    await db_session.commit()
    await db_session.refresh(summary)

    assert summary.kind == SummaryKind.NEWSLETTER


async def test_summary_kind_column_rejects_unknown_values(db_session, user_id):
    with pytest.raises(DataError):
        await db_session.execute(
            text(
                "INSERT INTO summaries (id, user_id, window_start, window_end, kind) "
                "VALUES (:id, :user_id, :window_start, :window_end, 'not-a-kind')"
            ),
            {
                "id": str(uuid.uuid4()),
                "user_id": user_id,
                "window_start": _WINDOW_START,
                "window_end": _WINDOW_END,
            },
        )
        await db_session.commit()
    await db_session.rollback()


def _alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _has_kind_column(db_session) -> bool:
    result = await db_session.execute(
        text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'summaries' AND column_name = 'kind'"
        )
    )
    return result.first() is not None


async def test_migration_backfills_existing_summaries_as_on_demand(db_session, user_id):
    """Downgrading past this migration removes `summaries.kind`. A summary
    created while it is gone reads back as `on_demand` after upgrading.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left without `summaries.kind`,
    which breaks every later test until `alembic upgrade head` is re-run.
    """
    config = _alembic_config()
    # Release this session's lock on `users`/`summaries` before the
    # synchronous alembic command (its own connection) alters `summaries`.
    # See test_add_summaries_table.py for the full story.
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    summary_id = str(uuid.uuid4())
    try:
        assert await _has_kind_column(db_session) is False

        await db_session.execute(
            text(
                "INSERT INTO summaries (id, user_id, window_start, window_end) "
                "VALUES (:id, :user_id, :window_start, :window_end)"
            ),
            {
                "id": summary_id,
                "user_id": user_id,
                "window_start": _WINDOW_START,
                "window_end": _WINDOW_END,
            },
        )
        await db_session.commit()

        command.upgrade(config, "head")
        await db_session.rollback()

        kind = (
            await db_session.execute(
                text("SELECT kind FROM summaries WHERE id = :id"), {"id": summary_id}
            )
        ).scalar_one()
        assert kind == "on_demand"
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
