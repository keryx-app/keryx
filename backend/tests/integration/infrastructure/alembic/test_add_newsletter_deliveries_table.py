"""Integration tests for the `newsletter_deliveries` table and the
`NewsletterDelivery` model (see
infrastructure/alembic/versions/c5e9a3b7d2f1_add_newsletter_deliveries_table.py
and infrastructure/models/newsletter.py).

Runs against the real test Postgres database (see
tests/integration/conftest.py). `newsletter_deliveries` is not cleared by
the shared `db_session` fixture; deleting the user cascades to it.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select, text
from sqlalchemy.exc import DataError, IntegrityError

from infrastructure.models.newsletter import (
    NewsletterDelivery,
    NewsletterDeliveryStatus,
)
from infrastructure.models.summary import Summary
from infrastructure.models.user import User

_DOWN_REVISION = "b8d4f2a6c1e9"  # the revision immediately before this migration

_SCHEDULED_FOR = datetime(2026, 11, 9, 5, 0, tzinfo=UTC)


@pytest.fixture
async def user_id(db_session):
    user = User(
        id=uuid.uuid4(),
        email=f"newsletter-delivery-{uuid.uuid4()}@example.com",
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    created_user_id = user.id
    yield created_user_id
    await db_session.rollback()
    await db_session.execute(delete(Summary).where(Summary.user_id == created_user_id))
    await db_session.execute(delete(User).where(User.id == created_user_id))
    await db_session.commit()


async def test_a_new_delivery_is_pending_with_empty_outcome_fields(db_session, user_id):
    delivery = NewsletterDelivery(user_id=user_id, scheduled_for=_SCHEDULED_FOR)
    db_session.add(delivery)
    await db_session.commit()

    stored = (
        await db_session.execute(
            select(NewsletterDelivery).where(NewsletterDelivery.id == delivery.id)
        )
    ).scalar_one()
    assert len(stored.id) == 36
    assert stored.status == NewsletterDeliveryStatus.PENDING
    assert stored.scheduled_for == _SCHEDULED_FOR
    assert stored.summary_id is None
    assert stored.resend_id is None
    assert stored.error is None
    assert stored.sent_at is None
    assert stored.created_at.tzinfo is not None


async def test_a_second_delivery_for_the_same_slot_is_rejected(db_session, user_id):
    db_session.add(NewsletterDelivery(user_id=user_id, scheduled_for=_SCHEDULED_FOR))
    await db_session.commit()

    db_session.add(NewsletterDelivery(user_id=user_id, scheduled_for=_SCHEDULED_FOR))
    with pytest.raises(
        IntegrityError, match="uq_newsletter_deliveries_user_id_scheduled_for"
    ):
        await db_session.commit()
    await db_session.rollback()


async def test_deliveries_for_different_slots_coexist(db_session, user_id):
    db_session.add(NewsletterDelivery(user_id=user_id, scheduled_for=_SCHEDULED_FOR))
    db_session.add(
        NewsletterDelivery(
            user_id=user_id, scheduled_for=_SCHEDULED_FOR + timedelta(days=1)
        )
    )
    await db_session.commit()

    rows = (
        await db_session.execute(
            select(NewsletterDelivery.id).where(NewsletterDelivery.user_id == user_id)
        )
    ).all()
    assert len(rows) == 2


async def test_status_rejects_unknown_values(db_session, user_id):
    with pytest.raises(DataError):
        await db_session.execute(
            text(
                "INSERT INTO newsletter_deliveries "
                "(id, user_id, scheduled_for, status) "
                "VALUES (:id, :user_id, :scheduled_for, 'not-a-real-status')"
            ),
            {
                "id": str(uuid.uuid4()),
                "user_id": user_id,
                "scheduled_for": _SCHEDULED_FOR,
            },
        )
    await db_session.rollback()


async def test_deleting_the_user_deletes_their_deliveries(db_session, user_id):
    delivery = NewsletterDelivery(user_id=user_id, scheduled_for=_SCHEDULED_FOR)
    db_session.add(delivery)
    await db_session.commit()
    delivery_id = delivery.id

    await db_session.execute(delete(User).where(User.id == user_id))
    await db_session.commit()

    remaining = await db_session.execute(
        select(NewsletterDelivery.id).where(NewsletterDelivery.id == delivery_id)
    )
    assert remaining.first() is None


async def test_deleting_the_summary_keeps_the_delivery_and_clears_the_link(
    db_session, user_id
):
    summary = Summary(
        user_id=user_id,
        window_start=_SCHEDULED_FOR - timedelta(days=1),
        window_end=_SCHEDULED_FOR,
    )
    db_session.add(summary)
    await db_session.commit()
    delivery = NewsletterDelivery(
        user_id=user_id, scheduled_for=_SCHEDULED_FOR, summary_id=summary.id
    )
    db_session.add(delivery)
    await db_session.commit()
    delivery_id = delivery.id

    await db_session.execute(delete(Summary).where(Summary.id == summary.id))
    await db_session.commit()

    summary_id = (
        await db_session.execute(
            select(NewsletterDelivery.summary_id).where(
                NewsletterDelivery.id == delivery_id
            )
        )
    ).scalar_one()
    assert summary_id is None


def _alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _regclass(db_session, name: str):
    result = await db_session.execute(text("SELECT to_regclass(:name)"), {"name": name})
    return result.scalar()


async def _enum_type_exists(db_session, name: str) -> bool:
    result = await db_session.execute(
        text("SELECT 1 FROM pg_type WHERE typname = :name"), {"name": name}
    )
    return result.first() is not None


async def test_migration_drops_and_recreates_the_table_and_enum(db_session):
    """NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left without the table, which breaks
    every later test until `just test-db-setup` is re-run."""
    config = _alembic_config()
    # Release this session's locks first: the synchronous alembic command
    # runs on its own connection and DROP TABLE would otherwise wait on us.
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        assert await _regclass(db_session, "newsletter_deliveries") is None
        assert not await _enum_type_exists(db_session, "newsletterdeliverystatus")
        await db_session.rollback()

        command.upgrade(config, "head")
        await db_session.rollback()
        assert await _regclass(db_session, "newsletter_deliveries") is not None
        assert await _enum_type_exists(db_session, "newsletterdeliverystatus")
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
