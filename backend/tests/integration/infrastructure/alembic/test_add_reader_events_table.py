"""Integration tests for the `reader_events` table and the `ReaderEvent`
model (see
infrastructure/alembic/versions/c3a7e1f9b5d2_add_reader_events_table.py and
infrastructure/models/user.py).

Runs against the real test Postgres database: the check constraint and the
unique expression index can only be exercised for real. `users` is not
cleared by the `db_session` fixture, so every test here creates a
uniquely-named user and deletes it explicitly (its events go with it,
`ON DELETE CASCADE`).
"""

import uuid
from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError

from api.domains.news.crud.entries import insert_news_entries
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from infrastructure.models.news import FeedType, NewsEntryModel
from infrastructure.models.user import (
    ReaderEvent,
    ReaderEventKind,
    ReaderEventSource,
    User,
)

_DOWN_REVISION = "f4c7a1b9d2e6"  # the revision immediately before this migration


async def _make_user(db_session) -> uuid.UUID:
    user = User(
        email=f"reader-{uuid.uuid4()}@example.com",
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user.id


async def _make_news_entry_id(db_session, external_id: str) -> str:
    news_source = await insert_news_source("Test Source", False, db_session)
    feed = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="A News Title",
                link=f"https://example.com/{external_id}",
                pub_date=datetime(2026, 1, 1, tzinfo=UTC),
                external_id=external_id,
            )
        ],
        feed.id,
        db_session,
    )
    result = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.external_id == external_id)
    )
    return result.scalar_one()


@pytest.fixture
async def user_id(db_session):
    uid = await _make_user(db_session)
    yield uid
    await db_session.rollback()
    await db_session.execute(delete(User).where(User.id == uid))
    await db_session.commit()


def _open(user_id, entry_id, occurred_at, source=ReaderEventSource.FEED):
    return ReaderEvent(
        user_id=user_id,
        kind=ReaderEventKind.OPEN,
        source=source,
        entry_id=entry_id,
        occurred_at=occurred_at,
    )


async def test_an_open_without_an_entry_id_is_rejected(db_session, user_id):
    db_session.add(
        ReaderEvent(
            user_id=user_id,
            kind=ReaderEventKind.OPEN,
            source=ReaderEventSource.FEED,
            story_update_id="some-story",
            occurred_at=datetime(2026, 11, 23, 9, 0, tzinfo=UTC),
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_an_expand_with_an_entry_id_is_rejected(db_session, user_id):
    entry_id = await _make_news_entry_id(db_session, "reader-events-ck-1")
    db_session.add(
        ReaderEvent(
            user_id=user_id,
            kind=ReaderEventKind.EXPAND,
            source=ReaderEventSource.BRIEFING,
            entry_id=entry_id,
            story_update_id=entry_id,
            occurred_at=datetime(2026, 11, 23, 9, 0, tzinfo=UTC),
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_a_second_open_on_the_same_utc_day_is_rejected(db_session, user_id):
    entry_id = await _make_news_entry_id(db_session, "reader-events-uq-1")
    db_session.add(_open(user_id, entry_id, datetime(2026, 11, 23, 9, 0, tzinfo=UTC)))
    await db_session.commit()

    db_session.add(
        _open(
            user_id,
            entry_id,
            datetime(2026, 11, 23, 22, 0, tzinfo=UTC),
            source=ReaderEventSource.BOOKMARKS,
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_an_open_on_the_next_utc_day_is_allowed(db_session, user_id):
    entry_id = await _make_news_entry_id(db_session, "reader-events-uq-2")
    db_session.add(_open(user_id, entry_id, datetime(2026, 11, 22, 23, 30, tzinfo=UTC)))
    db_session.add(_open(user_id, entry_id, datetime(2026, 11, 23, 0, 30, tzinfo=UTC)))
    await db_session.commit()

    result = await db_session.execute(
        select(ReaderEvent).where(ReaderEvent.user_id == user_id)
    )
    assert len(result.scalars().all()) == 2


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


async def test_migration_drops_and_recreates_reader_events(db_session, user_id):
    """Downgrading past this migration removes the table, both indexes and
    both enum types; upgrading back re-adds them.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left without `reader_events`, which
    breaks every later test until `alembic upgrade head` is re-run.
    """
    config = _alembic_config()
    # The user_id fixture's refresh left a read transaction open on `users`;
    # DROP TABLE reader_events needs a lock on `users` (FK) and would block.
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        await db_session.rollback()  # drop stale snapshot before re-querying
        assert await _regclass(db_session, "reader_events") is None
        assert (
            await _regclass(db_session, "uq_reader_events_user_kind_target_day") is None
        )
        assert (
            await _regclass(db_session, "ix_reader_events_user_id_kind_occurred_at")
            is None
        )
        assert not await _enum_type_exists(db_session, "readereventkind")
        assert not await _enum_type_exists(db_session, "readereventsource")

        command.upgrade(config, "head")
        await db_session.rollback()
        assert await _regclass(db_session, "reader_events") is not None
        assert (
            await _regclass(db_session, "uq_reader_events_user_kind_target_day")
            is not None
        )
        assert (
            await _regclass(db_session, "ix_reader_events_user_id_kind_occurred_at")
            is not None
        )
        assert await _enum_type_exists(db_session, "readereventkind")
        assert await _enum_type_exists(db_session, "readereventsource")
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
