"""Integration test for the classification_status/classification_model
columns added to news_entries (see infrastructure/alembic/versions/
<revision>_add_classification_status_and_model_to_news_entries.py).

Runs against the real test Postgres database (see
tests/integration/conftest.py) rather than mocking the DB, consistent with
every other integration test in this suite.
"""

from sqlalchemy import select

from api.crud.news import NewsItem, insert_news_entries, insert_news_source
from infrastructure.models.news import ClassificationStatus, FeedType, NewsEntryModel


async def test_new_entry_defaults_to_pending_status_with_no_model(db_session):
    source = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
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
