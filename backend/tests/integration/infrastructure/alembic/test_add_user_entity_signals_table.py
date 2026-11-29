"""Integration tests for the `user_entity_signals` table and the
`UserEntitySignal` model (KER-197; see
infrastructure/alembic/versions/*_add_user_entity_signals_table.py and
infrastructure/models/user.py).

Runs against the real test Postgres database: the primary key, the check
constraint and the cascades can only be exercised for real. `users` is not
cleared by the `db_session` fixture, so every test here creates a
uniquely-named user and deletes it explicitly (its signals go with it,
`ON DELETE CASCADE`).
"""

import uuid
from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError

from api.domains.taxonomy.crud.entities import get_or_create_entities
from infrastructure.models.news import Entity
from infrastructure.models.user import User, UserEntitySignal

_DOWN_REVISION = "a7c3e1f9d2b4"  # the revision immediately before this migration
_COMPUTED_AT = datetime(2026, 11, 25, 3, 0, tzinfo=UTC)


async def _make_user(db_session) -> uuid.UUID:
    user = User(
        email=f"entity-signals-{uuid.uuid4()}@example.com",
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user.id


@pytest.fixture
async def user_id(db_session):
    uid = await _make_user(db_session)
    yield uid
    await db_session.rollback()
    await db_session.execute(delete(User).where(User.id == uid))
    await db_session.commit()


@pytest.fixture
async def entity_id(db_session) -> str:
    ids = await get_or_create_entities(["NATO"], db_session)
    return ids["NATO"]


async def _signals(db_session, user_id) -> list[UserEntitySignal]:
    result = await db_session.execute(
        select(UserEntitySignal).where(UserEntitySignal.user_id == user_id)
    )
    return list(result.scalars().all())


async def test_a_signal_row_round_trips(db_session, user_id, entity_id):
    db_session.add(
        UserEntitySignal(
            user_id=user_id, entity_id=entity_id, weight=0.1, computed_at=_COMPUTED_AT
        )
    )
    await db_session.commit()

    [signal] = await _signals(db_session, user_id)
    assert signal.weight == 0.1
    assert signal.computed_at == _COMPUTED_AT


async def test_a_second_row_for_the_same_user_and_entity_is_rejected(
    db_session, user_id, entity_id
):
    for weight in (0.1, 0.2):
        db_session.add(
            UserEntitySignal(
                user_id=user_id,
                entity_id=entity_id,
                weight=weight,
                computed_at=_COMPUTED_AT,
            )
        )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


@pytest.mark.parametrize("weight", [0.0, -0.1])
async def test_a_weight_that_is_not_positive_is_rejected(
    db_session, user_id, entity_id, weight
):
    db_session.add(
        UserEntitySignal(
            user_id=user_id,
            entity_id=entity_id,
            weight=weight,
            computed_at=_COMPUTED_AT,
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_deleting_the_entity_deletes_its_signals(db_session, user_id, entity_id):
    db_session.add(
        UserEntitySignal(
            user_id=user_id, entity_id=entity_id, weight=0.1, computed_at=_COMPUTED_AT
        )
    )
    await db_session.commit()

    await db_session.execute(delete(Entity).where(Entity.id == entity_id))
    await db_session.commit()

    assert await _signals(db_session, user_id) == []


async def test_deleting_the_user_deletes_their_signals(db_session, entity_id):
    uid = await _make_user(db_session)
    db_session.add(
        UserEntitySignal(
            user_id=uid, entity_id=entity_id, weight=0.1, computed_at=_COMPUTED_AT
        )
    )
    await db_session.commit()

    await db_session.execute(delete(User).where(User.id == uid))
    await db_session.commit()

    assert await _signals(db_session, uid) == []


def _alembic_config() -> Config:
    """Builds the Alembic config without loading alembic.ini as a file -- see
    the identical helper in test_drop_votes_table.py. Assumes the test
    process's cwd is `backend/`."""
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _regclass(db_session, name: str):
    result = await db_session.execute(text("SELECT to_regclass(:name)"), {"name": name})
    return result.scalar()


async def test_migration_drops_and_recreates_user_entity_signals(db_session):
    """Downgrading past this migration removes the table and its index;
    upgrading back re-adds them.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left without `user_entity_signals`,
    which breaks every later test until `alembic upgrade head` is re-run.
    """
    config = _alembic_config()
    # Release any open read transaction: DROP TABLE needs locks on `users`
    # and `entities` (FKs) and would block behind it.
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        await db_session.rollback()
        assert await _regclass(db_session, "user_entity_signals") is None
        assert await _regclass(db_session, "ix_user_entity_signals_entity_id") is None

        command.upgrade(config, "head")
        await db_session.rollback()
        assert await _regclass(db_session, "user_entity_signals") is not None
        assert (
            await _regclass(db_session, "ix_user_entity_signals_entity_id") is not None
        )
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
