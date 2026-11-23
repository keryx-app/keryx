"""Integration tests for `api/crud/reader_events.py` against a real Postgres
instance -- the once-a-day rule lives in a unique expression index that only
a real database enforces. See `tests/integration/api/conftest.py` for the
persisted `test_user` and `superuser` fixtures.
"""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
    select_news_entry_ids_by_external_ids,
)
from api.crud.reader_events import insert_entry_open, insert_story_expand
from infrastructure.models.news import FeedType
from infrastructure.models.user import (
    ReaderEvent,
    ReaderEventKind,
    ReaderEventSource,
)


@pytest.fixture
async def entry_id(db_session) -> str:
    news_source = await insert_news_source("Test Source", False, db_session)
    feed = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    item = NewsItem(
        title="A News Title",
        link="https://example.com/a",
        pub_date=datetime(2024, 1, 1, tzinfo=UTC),
        external_id="ext-1",
    )
    await insert_news_entries([item], feed.id, db_session)
    [created_id] = await select_news_entry_ids_by_external_ids(["ext-1"], db_session)
    return created_id


async def _events(db_session, user_id) -> list[ReaderEvent]:
    result = await db_session.execute(
        select(ReaderEvent)
        .where(ReaderEvent.user_id == user_id)
        .order_by(ReaderEvent.occurred_at)
    )
    return list(result.scalars().all())


MORNING = datetime(2026, 11, 23, 9, 0, tzinfo=UTC)


async def test_insert_entry_open_records_the_open(db_session, test_user, entry_id):
    await insert_entry_open(
        test_user.id, entry_id, ReaderEventSource.FEED, MORNING, db_session
    )

    [event] = await _events(db_session, test_user.id)
    assert event.kind == ReaderEventKind.OPEN
    assert event.source == ReaderEventSource.FEED
    assert event.entry_id == entry_id
    assert event.item_id is None
    assert event.occurred_at == MORNING


async def test_a_repeat_open_on_the_same_utc_day_keeps_the_first(
    db_session, test_user, entry_id
):
    await insert_entry_open(
        test_user.id, entry_id, ReaderEventSource.FEED, MORNING, db_session
    )
    await insert_entry_open(
        test_user.id,
        entry_id,
        ReaderEventSource.BOOKMARKS,
        MORNING + timedelta(hours=10),
        db_session,
    )

    [event] = await _events(db_session, test_user.id)
    assert event.source == ReaderEventSource.FEED
    assert event.occurred_at == MORNING


async def test_an_open_on_the_next_utc_day_is_recorded(db_session, test_user, entry_id):
    late = datetime(2026, 11, 22, 23, 30, tzinfo=UTC)
    early_next_day = datetime(2026, 11, 23, 0, 30, tzinfo=UTC)

    await insert_entry_open(
        test_user.id, entry_id, ReaderEventSource.FEED, late, db_session
    )
    await insert_entry_open(
        test_user.id, entry_id, ReaderEventSource.FEED, early_next_day, db_session
    )

    events = await _events(db_session, test_user.id)
    assert [event.occurred_at for event in events] == [late, early_next_day]


async def test_the_day_boundary_is_utc_not_the_callers_offset(
    db_session, test_user, entry_id
):
    # 01:00 at +02:00 is 23:00 UTC on the 22nd: the same UTC day as 10:00 UTC
    # on the 22nd, so the second open is a repeat.
    athens = timezone(timedelta(hours=2))
    await insert_entry_open(
        test_user.id,
        entry_id,
        ReaderEventSource.FEED,
        datetime(2026, 11, 22, 10, 0, tzinfo=UTC),
        db_session,
    )
    await insert_entry_open(
        test_user.id,
        entry_id,
        ReaderEventSource.FEED,
        datetime(2026, 11, 23, 1, 0, tzinfo=athens),
        db_session,
    )

    events = await _events(db_session, test_user.id)
    assert len(events) == 1
    assert events[0].occurred_at.astimezone(UTC).date() == date(2026, 11, 22)


async def test_insert_story_expand_records_the_expand(db_session, test_user):
    await insert_story_expand(
        test_user.id, "story-1", ReaderEventSource.BRIEFING, MORNING, db_session
    )

    [event] = await _events(db_session, test_user.id)
    assert event.kind == ReaderEventKind.EXPAND
    assert event.source == ReaderEventSource.BRIEFING
    assert event.item_id == "story-1"
    assert event.entry_id is None


async def test_a_repeat_expand_on_the_same_utc_day_keeps_the_first(
    db_session, test_user
):
    await insert_story_expand(
        test_user.id, "story-1", ReaderEventSource.BRIEFING, MORNING, db_session
    )
    await insert_story_expand(
        test_user.id,
        "story-1",
        ReaderEventSource.FEED,
        MORNING + timedelta(hours=1),
        db_session,
    )

    [event] = await _events(db_session, test_user.id)
    assert event.source == ReaderEventSource.BRIEFING


async def test_an_open_and_an_expand_of_the_same_id_are_both_kept(
    db_session, test_user, entry_id
):
    # A standalone entry's id is also its story key.
    await insert_entry_open(
        test_user.id, entry_id, ReaderEventSource.FEED, MORNING, db_session
    )
    await insert_story_expand(
        test_user.id, entry_id, ReaderEventSource.FEED, MORNING, db_session
    )

    events = await _events(db_session, test_user.id)
    assert {event.kind for event in events} == {
        ReaderEventKind.OPEN,
        ReaderEventKind.EXPAND,
    }


async def test_another_users_open_does_not_block_yours(
    db_session, test_user, superuser, entry_id
):
    await insert_entry_open(
        superuser.id, entry_id, ReaderEventSource.FEED, MORNING, db_session
    )
    await insert_entry_open(
        test_user.id, entry_id, ReaderEventSource.FEED, MORNING, db_session
    )

    assert len(await _events(db_session, test_user.id)) == 1


async def test_a_naive_occurred_at_is_rejected(db_session, test_user, entry_id):
    with pytest.raises(ValueError):
        await insert_entry_open(
            test_user.id,
            entry_id,
            ReaderEventSource.FEED,
            datetime(2026, 11, 23, 9, 0),
            db_session,
        )
