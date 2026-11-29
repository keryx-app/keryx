"""Integration tests for linking regions to news entries
(api/domains/news/crud/entry_regions.py). Real Postgres (see
tests/integration/conftest.py).
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from api.domains.news.crud.entries import insert_news_entries
from api.domains.news.crud.entry_regions import link_regions_to_news_entry
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.taxonomy.crud.regions import (
    insert_region,
)
from infrastructure.models.news import (
    FeedType,
    NewsEntryModel,
    RegionKind,
    RegionRole,
    news_entry_regions,
)


@pytest.fixture
async def feed_id(db_session) -> str:
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    return source.id


async def _make_news_entry(db_session, feed_id: str, external_id: str) -> str:
    """Persists one news entry and returns its id -- Task 1's tests link
    regions to it."""
    await insert_news_entries(
        [
            NewsItem(
                title="A News Title",
                link=f"https://example.com/{external_id}",
                pub_date=datetime(2024, 1, 1, tzinfo=UTC),
                external_id=external_id,
            )
        ],
        feed_id,
        db_session,
    )
    result = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.external_id == external_id)
    )
    return result.scalar_one()


async def test_link_regions_to_news_entry_creates_rows_with_roles(db_session, feed_id):
    entry_id = await _make_news_entry(db_session, feed_id, "ext-link-1")
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)
    eu = await insert_region("EU", RegionKind.ALLIANCE, None, db_session)

    await link_regions_to_news_entry(
        entry_id,
        {france.id: RegionRole.SUBJECT, eu.id: RegionRole.MENTIONED},
        db_session,
    )

    rows = (
        await db_session.execute(
            select(news_entry_regions.c.region_id, news_entry_regions.c.role).where(
                news_entry_regions.c.news_entry_id == entry_id
            )
        )
    ).all()
    role_by_region_id = dict(rows)
    assert role_by_region_id == {
        france.id: RegionRole.SUBJECT,
        eu.id: RegionRole.MENTIONED,
    }


async def test_link_regions_to_news_entry_is_idempotent(db_session, feed_id):
    entry_id = await _make_news_entry(db_session, feed_id, "ext-link-2")
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)

    await link_regions_to_news_entry(
        entry_id, {france.id: RegionRole.SUBJECT}, db_session
    )
    await link_regions_to_news_entry(
        entry_id, {france.id: RegionRole.SUBJECT}, db_session
    )

    count = (
        await db_session.execute(
            select(func.count())
            .select_from(news_entry_regions)
            .where(news_entry_regions.c.news_entry_id == entry_id)
        )
    ).scalar_one()
    assert count == 1


async def test_link_regions_to_news_entry_does_nothing_for_empty_input(
    db_session, feed_id
):
    entry_id = await _make_news_entry(db_session, feed_id, "ext-link-3")

    await link_regions_to_news_entry(entry_id, {}, db_session)

    count = (
        await db_session.execute(
            select(func.count())
            .select_from(news_entry_regions)
            .where(news_entry_regions.c.news_entry_id == entry_id)
        )
    ).scalar_one()
    assert count == 0
