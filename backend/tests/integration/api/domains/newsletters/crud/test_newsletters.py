"""Integration tests for api/domains/newsletters/crud/newsletters.py against the real
test
Postgres database (see tests/integration/conftest.py). Deleting the user
in the fixture cascades to `newsletter_preferences`."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, func, select

from api.domains.newsletters.crud.newsletters import (
    delete_newsletter_preference,
    insert_newsletter_delivery,
    select_due_newsletter_preferences,
    select_newsletter_delivery,
    select_newsletter_preference,
    update_newsletter_delivery_outcome,
    update_newsletter_delivery_summary,
    update_newsletter_next_send_at,
    upsert_newsletter_preference,
)
from api.domains.newsletters.crud.summaries import insert_summary
from infrastructure.models.newsletter import (
    NewsletterDelivery,
    NewsletterDeliveryStatus,
    NewsletterFrequency,
    NewsletterPreference,
    Weekday,
)
from infrastructure.models.summary import SummaryKind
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


_NOW = datetime(2026, 11, 9, 6, 0, tzinfo=UTC)


async def _save_daily(user_id, next_send_at, db_session) -> None:
    await upsert_newsletter_preference(
        user_id,
        NewsletterFrequency.DAILY,
        7,
        None,
        "Europe/Athens",
        next_send_at,
        db_session,
    )


async def test_select_due_includes_past_rows(db_session, user_id):
    await _save_daily(user_id, _NOW - timedelta(hours=1), db_session)

    due = await select_due_newsletter_preferences(_NOW, db_session)
    await db_session.rollback()

    assert user_id in {item.user_id for item in due}


async def test_select_due_includes_rows_due_exactly_now(db_session, user_id):
    await _save_daily(user_id, _NOW, db_session)

    due = await select_due_newsletter_preferences(_NOW, db_session)
    await db_session.rollback()

    assert user_id in {item.user_id for item in due}
    mine = next(item for item in due if item.user_id == user_id)
    assert mine.next_send_at == _NOW
    assert mine.frequency == NewsletterFrequency.DAILY


async def test_select_due_excludes_future_rows(db_session, user_id):
    await _save_daily(user_id, _NOW + timedelta(seconds=1), db_session)

    due = await select_due_newsletter_preferences(_NOW, db_session)
    await db_session.rollback()

    assert user_id not in {item.user_id for item in due}


async def test_insert_delivery_returns_a_pending_delivery_id(db_session, user_id):
    delivery_id = await insert_newsletter_delivery(user_id, _NOW, db_session)
    await db_session.commit()

    assert delivery_id is not None
    row = (
        await db_session.execute(
            select(
                NewsletterDelivery.user_id,
                NewsletterDelivery.scheduled_for,
                NewsletterDelivery.status,
            ).where(NewsletterDelivery.id == delivery_id)
        )
    ).one()
    assert row.user_id == user_id
    assert row.scheduled_for == _NOW
    assert row.status == NewsletterDeliveryStatus.PENDING


async def test_insert_delivery_for_an_existing_slot_returns_none(db_session, user_id):
    first = await insert_newsletter_delivery(user_id, _NOW, db_session)
    second = await insert_newsletter_delivery(user_id, _NOW, db_session)
    await db_session.commit()

    assert first is not None
    assert second is None
    count = (
        await db_session.execute(
            select(func.count())
            .select_from(NewsletterDelivery)
            .where(NewsletterDelivery.user_id == user_id)
        )
    ).scalar_one()
    assert count == 1


async def test_update_next_send_at_moves_only_that_column(db_session, user_id):
    await _save_daily(user_id, _NOW, db_session)
    later = _NOW + timedelta(days=1)
    updated_at_before = (
        await db_session.execute(
            select(NewsletterPreference.updated_at).where(
                NewsletterPreference.user_id == user_id
            )
        )
    ).scalar_one()
    await db_session.commit()

    await update_newsletter_next_send_at(user_id, later, db_session)
    await db_session.commit()

    row = (
        await db_session.execute(
            select(
                NewsletterPreference.next_send_at,
                NewsletterPreference.send_hour,
                NewsletterPreference.timezone,
                NewsletterPreference.updated_at,
            ).where(NewsletterPreference.user_id == user_id)
        )
    ).one()
    assert row.updated_at == updated_at_before
    assert row.next_send_at == later
    assert row.send_hour == 7
    assert row.timezone == "Europe/Athens"


async def test_scheduler_crud_leaves_committing_to_the_caller(db_session, user_id):
    await _save_daily(user_id, _NOW, db_session)

    await insert_newsletter_delivery(user_id, _NOW, db_session)
    await update_newsletter_next_send_at(user_id, _NOW + timedelta(days=1), db_session)
    await db_session.rollback()

    assert (
        await db_session.execute(
            select(NewsletterDelivery.id).where(NewsletterDelivery.user_id == user_id)
        )
    ).first() is None
    next_send_at = (
        await db_session.execute(
            select(NewsletterPreference.next_send_at).where(
                NewsletterPreference.user_id == user_id
            )
        )
    ).scalar_one()
    assert next_send_at == _NOW


async def _pending_delivery(db_session, user_id) -> str:
    delivery_id = await insert_newsletter_delivery(user_id, _FIRST_SEND, db_session)
    await db_session.commit()
    return delivery_id


async def test_select_delivery_returns_the_delivery(db_session, user_id):
    delivery_id = await _pending_delivery(db_session, user_id)

    delivery = await select_newsletter_delivery(delivery_id, db_session)

    assert delivery.id == delivery_id
    assert delivery.user_id == user_id
    assert delivery.scheduled_for == _FIRST_SEND
    assert delivery.status == NewsletterDeliveryStatus.PENDING
    assert delivery.summary_id is None
    assert delivery.sent_at is None


async def test_select_delivery_returns_none_for_an_unknown_id(db_session, user_id):
    assert await select_newsletter_delivery(str(uuid.uuid4()), db_session) is None


async def test_update_delivery_summary_links_the_summary(db_session, user_id):
    delivery_id = await _pending_delivery(db_session, user_id)
    summary = await insert_summary(
        user_id,
        _FIRST_SEND - timedelta(days=1),
        _FIRST_SEND,
        db_session,
        kind=SummaryKind.NEWSLETTER,
    )

    await update_newsletter_delivery_summary(delivery_id, summary.id, db_session)

    delivery = await select_newsletter_delivery(delivery_id, db_session)
    assert delivery.summary_id == summary.id


async def test_update_outcome_marks_a_pending_delivery_sent(db_session, user_id):
    delivery_id = await _pending_delivery(db_session, user_id)

    changed = await update_newsletter_delivery_outcome(
        delivery_id, NewsletterDeliveryStatus.SENT, db_session, resend_id="re_123"
    )

    delivery = await select_newsletter_delivery(delivery_id, db_session)
    assert changed is True
    assert delivery.status == NewsletterDeliveryStatus.SENT
    assert delivery.resend_id == "re_123"
    assert delivery.sent_at is not None
    assert delivery.error is None


async def test_update_outcome_records_why_a_delivery_was_skipped(db_session, user_id):
    delivery_id = await _pending_delivery(db_session, user_id)

    await update_newsletter_delivery_outcome(
        delivery_id,
        NewsletterDeliveryStatus.SKIPPED,
        db_session,
        error="No news in the window",
    )

    delivery = await select_newsletter_delivery(delivery_id, db_session)
    assert delivery.status == NewsletterDeliveryStatus.SKIPPED
    assert delivery.error == "No news in the window"
    assert delivery.sent_at is None


async def test_update_outcome_never_changes_a_finished_delivery(db_session, user_id):
    delivery_id = await _pending_delivery(db_session, user_id)
    await update_newsletter_delivery_outcome(
        delivery_id, NewsletterDeliveryStatus.SENT, db_session, resend_id="re_123"
    )

    changed = await update_newsletter_delivery_outcome(
        delivery_id, NewsletterDeliveryStatus.FAILED, db_session, error="late failure"
    )

    delivery = await select_newsletter_delivery(delivery_id, db_session)
    assert changed is False
    assert delivery.status == NewsletterDeliveryStatus.SENT
    assert delivery.error is None
    assert delivery.resend_id == "re_123"
