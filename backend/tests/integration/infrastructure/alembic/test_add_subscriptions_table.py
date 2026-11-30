"""Integration tests for the `subscriptions` table and the `Subscription`
model (see
infrastructure/alembic/versions/c4d8a1f2b3e5_add_subscriptions_table.py and
infrastructure/models/subscription.py).

Runs against the real test Postgres database (see
tests/integration/conftest.py). `subscriptions` is not cleared by the shared
`db_session` fixture, so every test here deletes its own rows.
"""

import uuid
from datetime import datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select, text
from sqlalchemy.exc import DataError, IntegrityError

from infrastructure.models.subscription import Plan, Subscription
from infrastructure.models.user import User

_DOWN_REVISION = "a7c2e5d91b03"  # the revision immediately before this migration


def _new_user(user_id: uuid.UUID | None = None) -> User:
    return User(
        id=user_id or uuid.uuid4(),
        email=f"subscriber-{uuid.uuid4()}@example.com",
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )


@pytest.fixture
async def user_id(db_session):
    user = _new_user()
    db_session.add(user)
    await db_session.commit()
    created_user_id = user.id
    yield created_user_id
    await db_session.rollback()
    await db_session.execute(
        delete(Subscription).where(Subscription.user_id == created_user_id)
    )
    await db_session.execute(delete(User).where(User.id == created_user_id))
    await db_session.commit()


async def test_subscription_defaults_to_free_with_generated_id(db_session, user_id):
    subscription = Subscription(user_id=user_id)
    db_session.add(subscription)
    await db_session.commit()
    await db_session.refresh(subscription)

    assert subscription.id is not None
    assert subscription.plan == Plan.FREE
    assert isinstance(subscription.created_at, datetime)
    assert subscription.created_at.tzinfo is not None
    assert isinstance(subscription.updated_at, datetime)


async def test_a_user_can_have_only_one_subscription(db_session, user_id):
    db_session.add(Subscription(user_id=user_id, plan=Plan.FREE))
    await db_session.commit()

    db_session.add(Subscription(user_id=user_id, plan=Plan.FREE))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_deleting_the_user_cascades_to_their_subscription(db_session, user_id):
    subscription = Subscription(user_id=user_id)
    db_session.add(subscription)
    await db_session.commit()
    subscription_id = subscription.id

    await db_session.execute(delete(User).where(User.id == user_id))
    await db_session.commit()

    remaining = await db_session.execute(
        select(Subscription).where(Subscription.id == subscription_id)
    )
    assert remaining.first() is None


async def test_plan_column_rejects_unknown_values(db_session, user_id):
    with pytest.raises(DataError):
        await db_session.execute(
            text(
                "INSERT INTO subscriptions (id, user_id, plan) "
                "VALUES (:id, :user_id, 'not-a-real-plan')"
            ),
            {"id": str(uuid.uuid4()), "user_id": user_id},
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


async def test_migration_drops_table_and_backfills_free_plan_on_upgrade(db_session):
    """Downgrading past this migration removes `subscriptions`. A user
    created while it is gone gets a `free` row when upgrading back.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left without the `subscriptions`
    table, which breaks every later test until `alembic upgrade head` is
    re-run.
    """
    config = _alembic_config()
    # Release any lock this session holds on `users` before the synchronous
    # alembic command (its own connection) drops a table with an FK to it.
    # See test_add_summaries_table.py for the full story.
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    user_id = uuid.uuid4()
    try:
        assert await _regclass(db_session, "subscriptions") is None

        # Raw SQL, not the ORM: at this revision `users` lacks columns the
        # current model has (e.g. `hide_paywalled`), which the ORM would
        # name in its INSERT ... RETURNING.
        await db_session.execute(
            text(
                "INSERT INTO users (id, email, hashed_password, is_active,"
                " is_superuser, is_verified)"
                " VALUES (:id, :email, 'x', true, false, true)"
            ),
            {"id": user_id, "email": f"subscriber-{uuid.uuid4()}@example.com"},
        )
        await db_session.commit()

        command.upgrade(config, "head")
        await db_session.rollback()

        plan = (
            await db_session.execute(
                text("SELECT plan FROM subscriptions WHERE user_id = :user_id"),
                {"user_id": user_id},
            )
        ).scalar_one()
        assert plan == "free"
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
        await db_session.execute(delete(User).where(User.id == user_id))
        await db_session.commit()
