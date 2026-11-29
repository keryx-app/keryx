"""Integration tests for
api.domains.newsletters.service.delivery.schedule_due_newsletters
against the real test Postgres database (see tests/integration/conftest.py).

The scheduler claims every due preference in the database, not just this
test's, so assertions only look at this test's own users. Deleting a user
in the fixture cascades to their preference and deliveries.

Rows are read back with column selects: the session is created with
`expire_on_commit=False`, so re-selecting whole ORM objects could return
stale identity-map copies.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select

from api.domains.newsletters.crud.newsletters import upsert_newsletter_preference
from api.domains.newsletters.service.delivery import schedule_due_newsletters
from api.platform.database import SessionLocal
from infrastructure.models.newsletter import (
    NewsletterDelivery,
    NewsletterDeliveryStatus,
    NewsletterFrequency,
    NewsletterPreference,
    Weekday,
)
from infrastructure.models.user import User

_NOW = datetime(2026, 11, 9, 6, 0, tzinfo=UTC)  # Monday, 08:00 in Athens
_TODAY_0700_ATHENS = datetime(2026, 11, 9, 5, 0, tzinfo=UTC)
_TOMORROW_0700_ATHENS = datetime(2026, 11, 10, 5, 0, tzinfo=UTC)


@pytest.fixture
async def make_user(db_session):
    created: list[uuid.UUID] = []

    async def _make() -> uuid.UUID:
        user = User(
            id=uuid.uuid4(),
            email=f"newsletter-schedule-{uuid.uuid4()}@example.com",
            hashed_password="x",
            is_active=True,
            is_superuser=False,
            is_verified=True,
        )
        db_session.add(user)
        await db_session.commit()
        created.append(user.id)
        return user.id

    yield _make
    await db_session.rollback()
    await db_session.execute(delete(User).where(User.id.in_(created)))
    await db_session.commit()


async def _save(
    db_session,
    user_id,
    next_send_at,
    *,
    frequency=NewsletterFrequency.DAILY,
    send_hour=7,
    weekday=None,
):
    await upsert_newsletter_preference(
        user_id,
        frequency,
        send_hour,
        weekday,
        "Europe/Athens",
        next_send_at,
        db_session,
    )


async def _deliveries(db_session, user_id):
    result = await db_session.execute(
        select(
            NewsletterDelivery.id,
            NewsletterDelivery.scheduled_for,
            NewsletterDelivery.status,
        )
        .where(NewsletterDelivery.user_id == user_id)
        .order_by(NewsletterDelivery.scheduled_for)
    )
    return result.all()


async def _next_send_at(db_session, user_id):
    result = await db_session.execute(
        select(NewsletterPreference.next_send_at).where(
            NewsletterPreference.user_id == user_id
        )
    )
    return result.scalar_one()


async def test_a_due_reader_gets_one_pending_delivery_for_their_slot(
    db_session, make_user
):
    user_id = await make_user()
    await _save(db_session, user_id, _TODAY_0700_ATHENS)

    delivery_ids = await schedule_due_newsletters(_NOW, db_session)

    deliveries = await _deliveries(db_session, user_id)
    assert len(deliveries) == 1
    assert deliveries[0].scheduled_for == _TODAY_0700_ATHENS
    assert deliveries[0].status == NewsletterDeliveryStatus.PENDING
    assert deliveries[0].id in delivery_ids


async def test_a_due_daily_reader_moves_to_tomorrow(db_session, make_user):
    user_id = await make_user()
    await _save(db_session, user_id, _TODAY_0700_ATHENS)

    await schedule_due_newsletters(_NOW, db_session)

    assert await _next_send_at(db_session, user_id) == _TOMORROW_0700_ATHENS


async def test_a_due_weekly_reader_moves_to_next_week(db_session, make_user):
    user_id = await make_user()
    await _save(
        db_session,
        user_id,
        _TODAY_0700_ATHENS,
        frequency=NewsletterFrequency.WEEKLY,
        weekday=Weekday.MONDAY,
    )

    await schedule_due_newsletters(_NOW, db_session)

    assert await _next_send_at(db_session, user_id) == datetime(
        2026, 11, 16, 5, 0, tzinfo=UTC
    )


async def test_a_reader_due_exactly_now_is_scheduled(db_session, make_user):
    user_id = await make_user()
    await _save(db_session, user_id, _NOW, send_hour=8)  # 08:00 Athens = _NOW

    delivery_ids = await schedule_due_newsletters(_NOW, db_session)

    deliveries = await _deliveries(db_session, user_id)
    assert [d.scheduled_for for d in deliveries] == [_NOW]
    assert deliveries[0].id in delivery_ids
    assert await _next_send_at(db_session, user_id) == datetime(
        2026, 11, 10, 6, 0, tzinfo=UTC
    )


async def test_a_reader_not_yet_due_is_left_alone(db_session, make_user):
    user_id = await make_user()
    not_yet = _NOW + timedelta(hours=1)
    await _save(db_session, user_id, not_yet, send_hour=9)

    await schedule_due_newsletters(_NOW, db_session)

    assert await _deliveries(db_session, user_id) == []
    assert await _next_send_at(db_session, user_id) == not_yet


async def test_a_missed_slot_is_sent_once_late_not_skipped(db_session, make_user):
    """The scheduler was down for three days: the reader gets one delivery
    for the slot they were waiting on, and their next send is computed
    from now, not replayed slot by slot."""
    user_id = await make_user()
    three_days_ago = datetime(2026, 11, 6, 5, 0, tzinfo=UTC)
    await _save(db_session, user_id, three_days_ago)

    await schedule_due_newsletters(_NOW, db_session)

    deliveries = await _deliveries(db_session, user_id)
    assert [d.scheduled_for for d in deliveries] == [three_days_ago]
    assert await _next_send_at(db_session, user_id) == _TOMORROW_0700_ATHENS


async def test_running_twice_inserts_nothing_the_second_time(db_session, make_user):
    user_id = await make_user()
    await _save(db_session, user_id, _TODAY_0700_ATHENS)

    await schedule_due_newsletters(_NOW, db_session)
    second_run_ids = await schedule_due_newsletters(_NOW, db_session)

    deliveries = await _deliveries(db_session, user_id)
    assert len(deliveries) == 1
    assert deliveries[0].id not in second_run_ids


async def test_an_already_delivered_slot_is_not_delivered_again(db_session, make_user):
    """If a reader's `next_send_at` points at a slot that already has a
    delivery, the run records nothing new for it, leaves it out of the
    returned ids, and still advances `next_send_at`."""
    user_id = await make_user()
    await _save(db_session, user_id, _TODAY_0700_ATHENS)
    await schedule_due_newsletters(_NOW, db_session)
    await _save(db_session, user_id, _TODAY_0700_ATHENS)  # back to the sent slot

    delivery_ids = await schedule_due_newsletters(_NOW, db_session)

    deliveries = await _deliveries(db_session, user_id)
    assert len(deliveries) == 1
    assert deliveries[0].id not in delivery_ids
    assert await _next_send_at(db_session, user_id) == _TOMORROW_0700_ATHENS


async def test_a_reader_locked_by_another_run_is_skipped(db_session, make_user):
    """`SKIP LOCKED`: while another transaction holds the reader's row, this
    run neither waits for it nor schedules it."""
    user_id = await make_user()
    await _save(db_session, user_id, _TODAY_0700_ATHENS)

    async with SessionLocal() as other_run:
        await other_run.execute(
            select(NewsletterPreference.user_id)
            .where(NewsletterPreference.user_id == user_id)
            .with_for_update()
        )
        await schedule_due_newsletters(_NOW, db_session)
        await other_run.rollback()

    assert await _deliveries(db_session, user_id) == []
    assert await _next_send_at(db_session, user_id) == _TODAY_0700_ATHENS


async def test_several_due_readers_are_all_scheduled(db_session, make_user):
    first = await make_user()
    second = await make_user()
    await _save(db_session, first, _TODAY_0700_ATHENS)
    await _save(db_session, second, _TODAY_0700_ATHENS)

    delivery_ids = await schedule_due_newsletters(_NOW, db_session)

    for user_id in (first, second):
        deliveries = await _deliveries(db_session, user_id)
        assert len(deliveries) == 1
        assert deliveries[0].id in delivery_ids
