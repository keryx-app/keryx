"""Integration tests for the `bookmarks` table and the `Bookmark` model
(see infrastructure/alembic/versions/7a89ada0f157_add_bookmarks_table.py and
infrastructure/models/user.py).

Runs against the real test Postgres database (see
tests/integration/conftest.py) rather than mocking the DB, consistent with
every other test in this suite. The `db_session` fixture clears `bookmarks`
before and after each test; `users` is not cleared by the fixture, so every
test here creates a uniquely-named user and deletes it explicitly.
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
from infrastructure.models.user import Bookmark, User

_DOWN_REVISION = "a1f5c8d3e720"  # the revision immediately before this migration


async def _make_user(db_session, email: str) -> uuid.UUID:
    user = User(
        email=email,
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
    source = await insert_news_feed(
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
        source.id,
        db_session,
    )
    result = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.external_id == external_id)
    )
    return result.scalar_one()


@pytest.fixture
async def user_id(db_session):
    email = f"bookmarker-{uuid.uuid4()}@example.com"
    uid = await _make_user(db_session, email)
    yield uid
    await db_session.execute(delete(Bookmark).where(Bookmark.user_id == uid))
    await db_session.execute(delete(User).where(User.id == uid))
    await db_session.commit()


async def test_bookmark_created_at_defaults_to_now(db_session, user_id):
    entry_id = await _make_news_entry_id(db_session, "bookmark-default-1")

    bookmark = Bookmark(user_id=user_id, news_entry_id=entry_id)
    db_session.add(bookmark)
    await db_session.commit()
    await db_session.refresh(bookmark)

    assert isinstance(bookmark.created_at, datetime)
    assert bookmark.created_at.tzinfo is not None


async def test_one_bookmark_per_user_per_entry_is_enforced(db_session, user_id):
    entry_id = await _make_news_entry_id(db_session, "bookmark-unique-1")

    db_session.add(Bookmark(user_id=user_id, news_entry_id=entry_id))
    await db_session.commit()

    db_session.add(Bookmark(user_id=user_id, news_entry_id=entry_id))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_deleting_the_news_entry_cascades_to_its_bookmarks(db_session, user_id):
    entry_id = await _make_news_entry_id(db_session, "bookmark-cascade-1")
    db_session.add(Bookmark(user_id=user_id, news_entry_id=entry_id))
    await db_session.commit()

    await db_session.execute(
        delete(NewsEntryModel).where(NewsEntryModel.id == entry_id)
    )
    await db_session.commit()

    remaining = await db_session.execute(
        select(Bookmark).where(Bookmark.news_entry_id == entry_id)
    )
    assert remaining.first() is None


def _alembic_config() -> Config:
    """Builds the Alembic config without loading alembic.ini as a file --
    see the identical helper in test_drop_votes_table.py (avoids fileConfig()
    disabling unrelated loggers). Assumes the test process's cwd is
    `backend/`, true for every way this repo runs pytest."""
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _regclass(db_session, name: str):
    result = await db_session.execute(text("SELECT to_regclass(:name)"), {"name": name})
    return result.scalar()


async def test_migration_drops_and_recreates_bookmarks_table(db_session, user_id):
    """Downgrading past this migration removes the `bookmarks` table;
    upgrading back re-adds it so bookmarks insert again.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left without the `bookmarks` table,
    which breaks every later test (the `db_session` fixture's
    `delete(Bookmark)`) until `alembic upgrade head` is re-run.
    """
    entry_id = await _make_news_entry_id(db_session, "bookmark-migration-1")
    db_session.add(Bookmark(user_id=user_id, news_entry_id=entry_id))
    await db_session.commit()

    config = _alembic_config()
    command.downgrade(config, _DOWN_REVISION)
    try:
        await db_session.rollback()  # drop stale snapshot before re-querying
        assert await _regclass(db_session, "bookmarks") is None

        command.upgrade(config, "head")
        await db_session.rollback()
        assert await _regclass(db_session, "bookmarks") is not None

        # The recreated table accepts a fresh bookmark.
        await db_session.execute(
            text(
                "INSERT INTO bookmarks (id, user_id, news_entry_id) "
                "VALUES (:id, :user, :entry)"
            ),
            {
                "id": str(uuid.uuid4()),
                "user": user_id,
                "entry": entry_id,
            },
        )
        await db_session.commit()
        stored = await db_session.execute(
            text("SELECT count(*) FROM bookmarks WHERE news_entry_id = :entry"),
            {"entry": entry_id},
        )
        assert stored.scalar_one() == 1
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
