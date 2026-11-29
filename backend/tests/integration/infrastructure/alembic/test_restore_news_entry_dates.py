"""Integration test for the date-repair migration
(infrastructure/alembic/versions/a7c2e5d91b03_restore_news_entry_dates.py).

Runs against the real test Postgres (see tests/integration/conftest.py).
Before KER-117, every re-ingest overwrote `news_entries.date`, so articles
from feeds without a <pubDate> (formula1.com) ended up dated at the last
cron run that saw them. The migration clamps those dates back to
`ingested_at` and leaves untouched rows alone.
"""

from datetime import UTC, datetime

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from api.domains.news.crud.entries import insert_news_entries
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from infrastructure.models.news import FeedType

_DOWN_REVISION = "f68c4cd627c9"  # revision immediately before this migration


def _alembic_config() -> Config:
    """See the identical helper in
    test_add_classification_status_to_news_entries.py for why this builds
    Config() by hand instead of loading alembic.ini."""
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _set_dates(db_session, url: str, *, date, ingested_at) -> None:
    await db_session.execute(
        text(
            "UPDATE news_entries SET date = :date, ingested_at = :ingested_at "
            "WHERE url = :url"
        ),
        {"date": date, "ingested_at": ingested_at, "url": url},
    )
    await db_session.commit()


async def _date_of(db_session, url: str) -> datetime:
    return (
        await db_session.execute(
            text("SELECT date FROM news_entries WHERE url = :url"), {"url": url}
        )
    ).scalar_one()


async def test_migration_clamps_pushed_forward_dates_to_ingested_at(db_session):
    """Two rows: one whose date a later ingest pushed past its ingested_at
    (the F1 case), and one with a normal pubDate before ingested_at. Only
    the first changes.

    This migration changes no schema, so the rows are inserted at head,
    then the DB is downgraded one step and upgraded again to run it.

    NOTE: if this test fails between the downgrade and the final
    upgrade-to-head, the test DB is left a revision behind and later
    tests break. Recover with `uv run alembic upgrade head`.
    """
    news_source = await insert_news_source("Formula 1", False, db_session)
    feed = await insert_news_feed(
        "Formula 1 - Latest News",
        "https://www.formula1.com/en/latest/all.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    bumped_url = "https://www.formula1.com/en/latest/article/bumped.abc"
    normal_url = "https://www.formula1.com/en/latest/article/normal.def"
    await insert_news_entries(
        [
            NewsItem(
                title="Bumped",
                link=bumped_url,
                pub_date=datetime(2026, 10, 1, tzinfo=UTC),
                external_id=bumped_url,
            ),
            NewsItem(
                title="Normal",
                link=normal_url,
                pub_date=datetime(2026, 10, 1, tzinfo=UTC),
                external_id=normal_url,
            ),
        ],
        feed.id,
        db_session,
    )
    first_seen = datetime(2026, 10, 20, 18, 0, tzinfo=UTC)
    await _set_dates(
        db_session,
        bumped_url,
        date=datetime(2026, 10, 27, 9, 30, tzinfo=UTC),
        ingested_at=first_seen,
    )
    await _set_dates(
        db_session,
        normal_url,
        date=datetime(2026, 10, 20, 17, 45, tzinfo=UTC),
        ingested_at=first_seen,
    )

    config = _alembic_config()
    command.downgrade(config, _DOWN_REVISION)
    command.upgrade(config, "head")

    assert await _date_of(db_session, bumped_url) == first_seen
    assert await _date_of(db_session, normal_url) == datetime(
        2026, 10, 20, 17, 45, tzinfo=UTC
    )
