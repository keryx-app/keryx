"""Integration tests for the `news_sources` table + `news_feeds.news_source_id`
migration (see infrastructure/alembic/versions/31f60e7aff98_add_news_source_table.py).

Runs against the real test Postgres database (see tests/integration/conftest.py)
rather than mocking the DB, consistent with every other test in this suite.
"""

from alembic import command
from alembic.config import Config
from sqlalchemy import text

_DOWN_REVISION = "fd87c45ee6f7"  # the revision immediately before this migration


def _alembic_config() -> Config:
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


async def _is_nullable(db_session, table: str, column: str) -> bool:
    result = await db_session.execute(
        text(
            "SELECT is_nullable FROM information_schema.columns"
            " WHERE table_name = :table AND column_name = :column"
        ),
        {"table": table, "column": column},
    )
    return result.scalar_one() == "YES"


async def test_migration_adds_and_backfills_news_sources(db_session):
    """Downgrading past this migration removes `news_sources` and
    `news_feeds.news_source_id`; upgrading back creates the 17 reviewed
    publishers and links two pre-existing feeds (inserted directly, under
    the old schema, before the upgrade) to the right ones -- one from the
    original 29 feeds, one from the 9 added straight to production, to
    guard against a name mismatch in either half of the mapping.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left on the old schema, which breaks
    every later test until `alembic upgrade head` is re-run.
    """
    config = _alembic_config()
    command.downgrade(config, _DOWN_REVISION)
    try:
        await db_session.rollback()
        assert await _regclass(db_session, "news_sources") is None
        assert "news_source_id" not in await _column_names(db_session, "news_feeds")

        await db_session.execute(
            text(
                "INSERT INTO news_feeds (id, name, feed_url, feed_type)"
                " VALUES ('22222222-2222-2222-2222-222222222222',"
                " 'BBC News - World', 'https://example.com/bbc.xml', 'RSS'),"
                " ('33333333-3333-3333-3333-333333333333',"
                " 'bellingcat', 'https://example.com/bellingcat.xml', 'RSS'),"
                " ('44444444-4444-4444-4444-444444444444',"
                " 'Some Unmapped Feed', 'https://example.com/unmapped.xml', 'RSS')"
            )
        )
        await db_session.commit()

        command.upgrade(config, "head")
        await db_session.rollback()

        assert await _regclass(db_session, "news_sources") is not None
        columns = await _column_names(db_session, "news_feeds")
        assert "news_source_id" in columns
        assert not await _is_nullable(db_session, "news_feeds", "news_source_id")

        sources = await db_session.execute(text("SELECT name FROM news_sources"))
        assert {row.name for row in sources.fetchall()} == {
            "BBC",
            "The New York Times",
            "Financial Times",
            "The Wall Street Journal",
            "Formula 1",
            "TechCrunch",
            "Wired",
            "The Verge",
            "European Parliament",
            "The Guardian",
            "ESPN",
            "Euronews",
            "Euractiv",
            "France 24",
            "Politico",
            "TLDR News",
            "Bellingcat",
            "Unknown",
        }

        linked = await db_session.execute(
            text(
                "SELECT nf.id, ns.name FROM news_feeds nf"
                " JOIN news_sources ns ON ns.id = nf.news_source_id"
                " WHERE nf.id IN ("
                " '22222222-2222-2222-2222-222222222222',"
                " '33333333-3333-3333-3333-333333333333',"
                " '44444444-4444-4444-4444-444444444444')"
            )
        )
        names_by_id = {row.id: row.name for row in linked.fetchall()}
        assert names_by_id["22222222-2222-2222-2222-222222222222"] == "BBC"
        assert names_by_id["33333333-3333-3333-3333-333333333333"] == "Bellingcat"
        # A feed name not in the mapping (e.g. one added to production after
        # this migration was written) falls back to "Unknown" instead of
        # failing the migration's NOT NULL step.
        assert names_by_id["44444444-4444-4444-4444-444444444444"] == "Unknown"
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
