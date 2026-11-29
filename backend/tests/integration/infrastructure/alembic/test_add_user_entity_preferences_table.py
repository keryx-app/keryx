"""Integration tests for the `user_entity_preferences` table and the
`UserEntityPreference` model (see
infrastructure/alembic/versions/e5b9d1f3a7c4_add_user_entity_preferences_table.py
and infrastructure/models/user.py).

Runs against the real test Postgres database: the primary key and the
cascades can only be exercised for real. `users` is not cleared by the
`db_session` fixture, so every test here creates a uniquely-named user and
deletes it explicitly (its preferences go with it, `ON DELETE CASCADE`).
"""

import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError

from api.domains.taxonomy.crud.entities import get_or_create_entities
from infrastructure.models.news import Entity
from infrastructure.models.user import EntityRule, User, UserEntityPreference

_DOWN_REVISION = "d8e2f4a6b1c3"  # the revision immediately before this migration


async def _make_user(db_session) -> uuid.UUID:
    user = User(
        email=f"entity-prefs-{uuid.uuid4()}@example.com",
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


async def _preferences(db_session, user_id) -> list[UserEntityPreference]:
    result = await db_session.execute(
        select(UserEntityPreference).where(UserEntityPreference.user_id == user_id)
    )
    return list(result.scalars().all())


async def test_a_row_gets_both_timestamps_by_default(db_session, user_id, entity_id):
    db_session.add(
        UserEntityPreference(
            user_id=user_id, entity_id=entity_id, rule=EntityRule.FOLLOW
        )
    )
    await db_session.commit()

    [preference] = await _preferences(db_session, user_id)
    assert preference.rule == EntityRule.FOLLOW
    assert preference.created_at is not None
    assert preference.updated_at == preference.created_at


async def test_a_second_row_for_the_same_user_and_entity_is_rejected(
    db_session, user_id, entity_id
):
    db_session.add(
        UserEntityPreference(
            user_id=user_id, entity_id=entity_id, rule=EntityRule.FOLLOW
        )
    )
    await db_session.commit()

    db_session.add(
        UserEntityPreference(user_id=user_id, entity_id=entity_id, rule=EntityRule.MUTE)
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_deleting_the_entity_deletes_its_preferences(
    db_session, user_id, entity_id
):
    db_session.add(
        UserEntityPreference(user_id=user_id, entity_id=entity_id, rule=EntityRule.LESS)
    )
    await db_session.commit()

    await db_session.execute(delete(Entity).where(Entity.id == entity_id))
    await db_session.commit()

    assert await _preferences(db_session, user_id) == []


async def test_deleting_the_user_deletes_their_preferences(db_session, entity_id):
    uid = await _make_user(db_session)
    db_session.add(
        UserEntityPreference(user_id=uid, entity_id=entity_id, rule=EntityRule.MUTE)
    )
    await db_session.commit()

    await db_session.execute(delete(User).where(User.id == uid))
    await db_session.commit()

    assert await _preferences(db_session, uid) == []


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


async def _enum_type_exists(db_session, name: str) -> bool:
    result = await db_session.execute(
        text("SELECT count(*) FROM pg_type WHERE typname = :name"), {"name": name}
    )
    return result.scalar_one() > 0


async def test_migration_drops_and_recreates_user_entity_preferences(db_session):
    """Downgrading past this migration removes the table, its index and the
    enum type; upgrading back re-adds them.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left without
    `user_entity_preferences`, which breaks every later test until
    `alembic upgrade head` is re-run.
    """
    config = _alembic_config()
    # Release any open read transaction: DROP TABLE needs locks on `users`
    # and `entities` (FKs) and would block behind it.
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        await db_session.rollback()  # drop stale snapshot before re-querying
        assert await _regclass(db_session, "user_entity_preferences") is None
        assert (
            await _regclass(db_session, "ix_user_entity_preferences_entity_id") is None
        )
        assert not await _enum_type_exists(db_session, "entityrule")

        command.upgrade(config, "head")
        await db_session.rollback()
        assert await _regclass(db_session, "user_entity_preferences") is not None
        assert (
            await _regclass(db_session, "ix_user_entity_preferences_entity_id")
            is not None
        )
        assert await _enum_type_exists(db_session, "entityrule")
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
