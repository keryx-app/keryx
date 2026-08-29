"""Integration tests for `api/crud/entities.py` and the case-insensitive
uniqueness of `entities.name`.

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so the `lower(name)` unique index from
migration `6152733c8130` -- and the real ON CONFLICT / GROUP BY behaviour of
the crud functions -- is exercised for real rather than assumed via a mock.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from api.crud.news import NewsItem, insert_news_entries, insert_news_source
from infrastructure.models.news import (
    Entity,
    FeedType,
    NewsEntryModel,
)


@pytest.fixture
async def source_id(db_session) -> str:
    source = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )
    return source.id


async def _make_news_entry(db_session, source_id: str, external_id: str) -> str:
    """Persists one news entry and returns its id -- Task 2's tests link
    entities to it."""
    await insert_news_entries(
        [
            NewsItem(
                title="A News Title",
                link=f"https://example.com/{external_id}",
                pub_date=datetime(2024, 1, 1, tzinfo=UTC),
                external_id=external_id,
            )
        ],
        source_id,
        db_session,
    )
    result = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.external_id == external_id)
    )
    return result.scalar_one()


async def test_entities_name_is_case_insensitively_unique(db_session):
    db_session.add(Entity(name="Manchester United"))
    await db_session.commit()

    db_session.add(Entity(name="manchester united"))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()
