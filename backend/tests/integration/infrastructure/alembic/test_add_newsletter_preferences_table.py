"""Integration tests for the `newsletter_preferences` table and the
`NewsletterPreference` model (see
infrastructure/alembic/versions/b8d4f2a6c1e9_add_newsletter_preferences_table.py
and infrastructure/models/newsletter.py).

Runs against the real test Postgres database (see
tests/integration/conftest.py). `newsletter_preferences` is not cleared by
the shared `db_session` fixture; deleting the user cascades to it.
"""

import uuid
from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select, text
from sqlalchemy.exc import DataError, IntegrityError

from infrastructure.models.newsletter import (
    NewsletterFrequency,
    NewsletterPreference,
    Weekday,
)
from infrastructure.models.user import User

_DOWN_REVISION = "e3a7c91d4b26"  # the revision immediately before this migration

_NEXT_SEND_AT = datetime(2026, 11, 9, 5, 0, tzinfo=UTC)


def _new_user() -> User:
    return User(
        id=uuid.uuid4(),
        email=f"newsletter-{uuid.uuid4()}@example.com",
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
    await db_session.execute(delete(User).where(User.id == created_user_id))
    await db_session.commit()


def _preference(user_id, **overrides) -> NewsletterPreference:
    values = {
        "user_id": user_id,
        "frequency": NewsletterFrequency.DAILY,
        "send_hour": 7,
        "weekday": None,
        "timezone": "Europe/Athens",
        "next_send_at": _NEXT_SEND_AT,
    }
    values.update(overrides)
    return NewsletterPreference(**values)


async def test_a_daily_preference_round_trips_with_timestamps(db_session, user_id):
    db_session.add(_preference(user_id))
    await db_session.commit()

    stored = (
        await db_session.execute(
            select(NewsletterPreference).where(NewsletterPreference.user_id == user_id)
        )
    ).scalar_one()
    assert stored.frequency == NewsletterFrequency.DAILY
    assert stored.send_hour == 7
    assert stored.weekday is None
    assert stored.timezone == "Europe/Athens"
    assert stored.next_send_at == _NEXT_SEND_AT
    assert stored.created_at.tzinfo is not None
    assert stored.updated_at.tzinfo is not None


async def test_a_weekly_preference_stores_its_weekday(db_session, user_id):
    db_session.add(
        _preference(
            user_id, frequency=NewsletterFrequency.WEEKLY, weekday=Weekday.MONDAY
        )
    )
    await db_session.commit()

    stored = (
        await db_session.execute(
            select(NewsletterPreference).where(NewsletterPreference.user_id == user_id)
        )
    ).scalar_one()
    assert stored.weekday == Weekday.MONDAY


async def test_a_user_can_have_only_one_preference(db_session, user_id):
    db_session.add(_preference(user_id))
    await db_session.commit()

    db_session.add(_preference(user_id))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


@pytest.mark.parametrize("send_hour", [-1, 24])
async def test_send_hour_must_be_between_0_and_23(db_session, user_id, send_hour):
    db_session.add(_preference(user_id, send_hour=send_hour))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_weekday_rejects_unknown_values(db_session, user_id):
    with pytest.raises(DataError):
        await db_session.execute(
            text(
                "INSERT INTO newsletter_preferences "
                "(user_id, frequency, send_hour, weekday, timezone, next_send_at) "
                "VALUES (:user_id, 'weekly', 7, 'funday', 'UTC', now())"
            ),
            {"user_id": user_id},
        )
        await db_session.commit()
    await db_session.rollback()


async def test_weekly_requires_a_weekday(db_session, user_id):
    db_session.add(
        _preference(user_id, frequency=NewsletterFrequency.WEEKLY, weekday=None)
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_daily_rejects_a_weekday(db_session, user_id):
    db_session.add(_preference(user_id, weekday=Weekday.THURSDAY))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_frequency_rejects_unknown_values(db_session, user_id):
    with pytest.raises(DataError):
        await db_session.execute(
            text(
                "INSERT INTO newsletter_preferences "
                "(user_id, frequency, send_hour, timezone, next_send_at) "
                "VALUES (:user_id, 'monthly', 7, 'UTC', now())"
            ),
            {"user_id": user_id},
        )
        await db_session.commit()
    await db_session.rollback()


async def test_deleting_the_user_cascades_to_their_preference(db_session, user_id):
    db_session.add(_preference(user_id))
    await db_session.commit()

    await db_session.execute(delete(User).where(User.id == user_id))
    await db_session.commit()

    remaining = await db_session.execute(
        select(NewsletterPreference).where(NewsletterPreference.user_id == user_id)
    )
    assert remaining.first() is None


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


async def test_migration_drops_and_recreates_the_table_and_enums(db_session):
    """Downgrading past this migration removes `newsletter_preferences` and
    the `newsletterfrequency` and `weekday` types; upgrading back re-creates
    all three.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left without the table, which breaks
    every later test until `alembic upgrade head` is re-run.
    """
    config = _alembic_config()
    # Release any lock this session holds on `users` before the synchronous
    # alembic command (its own connection) drops a table with an FK to it.
    # See test_add_summaries_table.py for the full story.
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        assert await _regclass(db_session, "newsletter_preferences") is None
        assert await _enum_type_exists(db_session, "newsletterfrequency") is False
        assert await _enum_type_exists(db_session, "weekday") is False

        command.upgrade(config, "head")
        await db_session.rollback()

        assert await _regclass(db_session, "newsletter_preferences") is not None
        assert await _enum_type_exists(db_session, "newsletterfrequency") is True
        assert await _enum_type_exists(db_session, "weekday") is True
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
