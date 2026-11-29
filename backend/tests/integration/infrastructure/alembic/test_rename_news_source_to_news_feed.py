"""Integration tests for the `news_sources` -> `news_feeds` rename migration
(see infrastructure/alembic/versions/fd87c45ee6f7_rename_news_source_to_news_feed.py).

Runs against the real test Postgres database (see tests/integration/conftest.py)
rather than mocking the DB, consistent with every other test in this suite.
"""

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from infrastructure.models.news import FeedType

_DOWN_REVISION = "00b946e6357a"  # the revision immediately before this migration


def _alembic_config() -> Config:
    """Builds the Alembic config without loading alembic.ini as a file --
    see the identical helper in test_add_bookmarks_table.py (avoids
    fileConfig() disabling unrelated loggers). Assumes the test process's cwd
    is `backend/`, true for every way this repo runs pytest."""
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _regclass(db_session, name: str):
    result = await db_session.execute(text("SELECT to_regclass(:name)"), {"name": name})
    return result.scalar()


async def _column_names(db_session, table: str) -> set[str]:
    result = await db_session.execute(
        text(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_name = :table"
        ),
        {"table": table},
    )
    return {row.column_name for row in result.fetchall()}


async def test_migration_renames_table_and_column(db_session):
    """Downgrading past this migration restores `news_sources` /
    `news_entries.news_source_id`; upgrading back renames them to
    `news_feeds` / `news_entries.news_feed_id`, and the renamed table/column
    accept a fresh row under their new names.

    NOTE: at `_DOWN_REVISION`, "news_sources" means the OLD pre-rename table
    (what this migration renames to `news_feeds` -- shaped like a feed:
    `feed_url`/`feed_type`). At `head`, a LATER migration (KER-133,
    31f60e7aff98) introduces its own unrelated `news_sources` table (the
    publisher concept, shaped like `name`/`is_paywalled`) -- the name is
    reused by coincidence. So this test checks `news_feeds`' shape to prove
    the rename happened, rather than asserting "news_sources" doesn't exist
    at head, which would no longer be true for an unrelated reason.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left on the old schema, which breaks
    every later test (they all assume `news_feeds`/`news_feed_id`) until
    `alembic upgrade head` is re-run.
    """
    config = _alembic_config()
    command.downgrade(config, _DOWN_REVISION)
    try:
        await db_session.rollback()
        assert await _regclass(db_session, "news_sources") is not None
        assert await _regclass(db_session, "news_feeds") is None
        assert "feed_url" in await _column_names(db_session, "news_sources")
        assert "news_source_id" in await _column_names(db_session, "news_entries")

        command.upgrade(config, "head")
        await db_session.rollback()
        assert await _regclass(db_session, "news_feeds") is not None
        feed_columns = await _column_names(db_session, "news_feeds")
        assert "feed_url" in feed_columns
        # The news_sources that exists at head is KER-133's unrelated
        # publisher table, not this migration's renamed-away table -- it has
        # no feed_url/feed_type.
        source_columns = await _column_names(db_session, "news_sources")
        assert "feed_url" not in source_columns
        columns = await _column_names(db_session, "news_entries")
        assert "news_feed_id" in columns
        assert "news_source_id" not in columns

        news_source = await insert_news_source("Test Source", False, db_session)
        feed = await insert_news_feed(
            "Reuters",
            "https://example.com/reuters.xml",
            FeedType.RSS,
            news_source.id,
            db_session,
        )
        await db_session.execute(
            text(
                "INSERT INTO news_entries (id, title, url, news_feed_id) "
                "VALUES (:id, 'A Title', 'https://example.com/a', :feed_id)"
            ),
            {"id": "11111111-1111-1111-1111-111111111111", "feed_id": feed.id},
        )
        await db_session.commit()
        stored = await db_session.execute(
            text("SELECT count(*) FROM news_entries WHERE news_feed_id = :feed_id"),
            {"feed_id": feed.id},
        )
        assert stored.scalar_one() == 1
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
