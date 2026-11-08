"""Integration tests for api/crud/newsletters.py against the real test
Postgres database (see tests/integration/conftest.py). Deleting the user
in the fixture cascades to `newsletter_preferences`."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, func, select

from api.crud.newsletters import (
    delete_newsletter_preference,
    select_newsletter_preference,
    upsert_newsletter_preference,
)
from infrastructure.models.newsletter import (
    NewsletterFrequency,
    NewsletterPreference,
    Weekday,
)
from infrastructure.models.user import User

_FIRST_SEND = datetime(2026, 11, 9, 5, 0, tzinfo=UTC)
_SECOND_SEND = datetime(2026, 11, 16, 6, 0, tzinfo=UTC)


@pytest.fixture
async def user_id(db_session):
    user = User(
        email=f"newsletter-crud-{uuid.uuid4()}@example.com",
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
    await db_session.execute(delete(User).where(User.id == created_user_id))
    await db_session.commit()


async def _row_count(db_session, user_id) -> int:
    result = await db_session.execute(
        select(func.count())
        .select_from(NewsletterPreference)
        .where(NewsletterPreference.user_id == user_id)
    )
    return result.scalar_one()


async def test_select_returns_none_when_the_newsletter_is_off(db_session, user_id):
    assert await select_newsletter_preference(user_id, db_session) is None


async def test_upsert_inserts_and_returns_the_preference(db_session, user_id):
    item = await upsert_newsletter_preference(
        user_id,
        NewsletterFrequency.DAILY,
        7,
        None,
        "Europe/Athens",
        _FIRST_SEND,
        db_session,
    )

    assert item.user_id == user_id
    assert item.frequency == NewsletterFrequency.DAILY
    assert item.send_hour == 7
    assert item.weekday is None
    assert item.timezone == "Europe/Athens"
    assert item.next_send_at == _FIRST_SEND
    assert await select_newsletter_preference(user_id, db_session) == item


async def test_upsert_updates_the_existing_row(db_session, user_id):
    await upsert_newsletter_preference(
        user_id,
        NewsletterFrequency.DAILY,
        7,
        None,
        "Europe/Athens",
        _FIRST_SEND,
        db_session,
    )

    item = await upsert_newsletter_preference(
        user_id,
        NewsletterFrequency.WEEKLY,
        8,
        Weekday.MONDAY,
        "Europe/London",
        _SECOND_SEND,
        db_session,
    )

    assert item.frequency == NewsletterFrequency.WEEKLY
    assert item.send_hour == 8
    assert item.weekday == Weekday.MONDAY
    assert item.timezone == "Europe/London"
    assert item.next_send_at == _SECOND_SEND
    assert item.updated_at >= item.created_at
    assert await _row_count(db_session, user_id) == 1


async def test_upsert_can_switch_weekly_back_to_daily(db_session, user_id):
    await upsert_newsletter_preference(
        user_id,
        NewsletterFrequency.WEEKLY,
        8,
        Weekday.MONDAY,
        "UTC",
        _FIRST_SEND,
        db_session,
    )

    item = await upsert_newsletter_preference(
        user_id,
        NewsletterFrequency.DAILY,
        8,
        None,
        "UTC",
        _SECOND_SEND,
        db_session,
    )

    assert item.frequency == NewsletterFrequency.DAILY
    assert item.weekday is None


async def test_delete_removes_the_preference(db_session, user_id):
    await upsert_newsletter_preference(
        user_id,
        NewsletterFrequency.DAILY,
        7,
        None,
        "UTC",
        _FIRST_SEND,
        db_session,
    )

    await delete_newsletter_preference(user_id, db_session)

    assert await select_newsletter_preference(user_id, db_session) is None


async def test_delete_is_a_noop_when_the_newsletter_is_already_off(db_session, user_id):
    await delete_newsletter_preference(user_id, db_session)

    assert await select_newsletter_preference(user_id, db_session) is None


async def test_delete_only_affects_the_given_user(db_session, user_id):
    await upsert_newsletter_preference(
        user_id,
        NewsletterFrequency.DAILY,
        7,
        None,
        "UTC",
        _FIRST_SEND,
        db_session,
    )

    await delete_newsletter_preference(uuid.uuid4(), db_session)

    assert await select_newsletter_preference(user_id, db_session) is not None
