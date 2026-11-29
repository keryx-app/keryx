"""Integration test for the classification_status/classification_model
columns added to news_entries (see infrastructure/alembic/versions/
37a08c528c93_add_classification_status_and_model_to_.py).

Runs against the real test Postgres database (see
tests/integration/conftest.py) rather than mocking the DB, consistent with
every other integration test in this suite.
"""

from alembic import command
from alembic.config import Config
from sqlalchemy import select, text

from api.domains.news.crud.entries import insert_news_entries
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import ClassificationStatus, FeedType, NewsEntryModel


async def test_new_entry_defaults_to_pending_status_with_no_model(db_session):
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
                title="Some headline",
                link="https://example.com/article",
                pub_date="2026-01-01T00:00:00Z",
                external_id="article-1",
            )
        ],
        source.id,
        db_session,
    )

    result = await db_session.execute(
        select(
            NewsEntryModel.classification_status, NewsEntryModel.classification_model
        ).where(NewsEntryModel.external_id == "article-1")
    )
    status, model = result.one()

    assert status == ClassificationStatus.PENDING
    assert model is None


_DOWN_REVISION = "d70c22a4fe40"  # the revision immediately before this migration


def _alembic_config() -> Config:
    """Builds the Alembic config without loading alembic.ini as a file.

    `Config("alembic.ini")` sets `config_file_name`, which makes
    `infrastructure/alembic/env.py` call `logging.config.fileConfig(...)`.
    That defaults to `disable_existing_loggers=True`, which silences every
    logger not explicitly listed in alembic.ini's [loggers] section (just
    root/sqlalchemy/alembic) -- including api.domains.news.service.tagging and
    api.platform.readers.rss_reader -- for the rest of the pytest process. That
    broke unrelated caplog-based tests whenever they ran after this one.
    Setting script_location directly leaves config_file_name as None, so
    env.py's `if config.config_file_name is not None` guard skips
    fileConfig() entirely. Assumes the test process's cwd is `backend/`
    (true for every way this repo runs pytest -- see Justfile's
    `test-integration` target and this package's own conftest.py), since
    `script_location` is resolved relative to it.
    """
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _entry_id(external_id: str, db_session) -> str:
    result = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.external_id == external_id)
    )
    return result.scalar_one()


async def test_migration_backfills_existing_rows_from_tag_presence(db_session):
    """Simulates entries that existed before this migration ran: one already
    tagged, one not. After downgrading (dropping the two new columns) and
    re-upgrading (re-adding them and running the backfill), the tagged entry
    must land on `classified` and the untagged one on `failed` -- never
    `pending`, since pre-existing rows aren't given the benefit of the
    doubt. Both must be stamped with the current classification model.

    NOTE: if this test fails partway between the downgrade and the final
    upgrade-to-head in the `finally` block, the test database is left
    without the classification_status/classification_model columns, which
    will break every other test that runs afterward in the same session
    until fixed. Re-run the migration command from Task 1's Step 5 to
    recover (`alembic upgrade head` is idempotent).
    """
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
                title="Tagged entry",
                link="https://example.com/tagged",
                pub_date="2026-01-01T00:00:00Z",
                external_id="tagged-1",
            ),
            NewsItem(
                title="Untagged entry",
                link="https://example.com/untagged",
                pub_date="2026-01-01T00:00:00Z",
                external_id="untagged-1",
            ),
        ],
        source.id,
        db_session,
    )
    tagged_id = await _entry_id("tagged-1", db_session)
    untagged_id = await _entry_id("untagged-1", db_session)

    category = await insert_tag_category("Sports", db_session)
    tag = await insert_tag("Football", category.id, db_session)
    await set_news_entry_tag(tagged_id, tag.id, db_session)

    config = _alembic_config()
    command.downgrade(config, _DOWN_REVISION)
    try:
        command.upgrade(config, "head")

        result = await db_session.execute(
            text(
                "SELECT id, classification_status, classification_model "
                "FROM news_entries WHERE id IN (:tagged_id, :untagged_id)"
            ),
            {"tagged_id": tagged_id, "untagged_id": untagged_id},
        )
        rows = {row.id: row for row in result.fetchall()}

        assert rows[tagged_id].classification_status == "classified"
        assert rows[tagged_id].classification_model == "claude-haiku-4-5"
        assert rows[untagged_id].classification_status == "failed"
        assert rows[untagged_id].classification_model == "claude-haiku-4-5"
    finally:
        command.upgrade(config, "head")
