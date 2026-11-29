"""Queries for `news_sources` and `news_feeds`, and per-feed ingestion stats."""

from datetime import datetime

from sqlalchemy import case, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.news.types import NewsFeedItem, NewsFeedStatsItem, NewsSourceItem
from infrastructure.models.news import (
    FeedType,
    NewsEntryModel,
    NewsFeed,
    NewsSource,
)


async def select_news_feeds(db: AsyncSession) -> list[NewsFeedItem]:
    q = select(NewsFeed)
    result = await db.execute(q)
    return [NewsFeedItem.model_validate(row[0]) for row in result.fetchall()]


async def insert_news_feed(
    name: str, feed_url: str, feed_type: FeedType, news_source_id: str, db: AsyncSession
) -> NewsFeedItem:
    stmt = (
        insert(NewsFeed)
        .values(
            name=name,
            feed_url=feed_url,
            feed_type=feed_type,
            news_source_id=news_source_id,
        )
        .returning(NewsFeed)
    )
    result = await db.execute(stmt)
    await db.commit()
    created_feed = result.fetchone()[0]
    return NewsFeedItem.model_validate(created_feed)


async def select_news_source_by_name(
    name: str, db: AsyncSession
) -> NewsSourceItem | None:
    q = select(NewsSource).where(NewsSource.name == name)
    result = await db.execute(q)
    row = result.fetchone()
    return NewsSourceItem.model_validate(row[0]) if row else None


async def insert_news_source(
    name: str, is_paywalled: bool, db: AsyncSession
) -> NewsSourceItem:
    stmt = (
        insert(NewsSource)
        .values(name=name, is_paywalled=is_paywalled)
        .returning(NewsSource)
    )
    result = await db.execute(stmt)
    await db.commit()
    created_source = result.fetchone()[0]
    return NewsSourceItem.model_validate(created_source)


async def update_news_source_is_paywalled(
    news_source_id: str, is_paywalled: bool, db: AsyncSession
) -> NewsSourceItem:
    stmt = (
        update(NewsSource)
        .where(NewsSource.id == news_source_id)
        .values(is_paywalled=is_paywalled)
        .returning(NewsSource)
    )
    result = await db.execute(stmt)
    await db.commit()
    updated_source = result.fetchone()[0]
    return NewsSourceItem.model_validate(updated_source)


async def select_news_feed_stats(
    cutoff: datetime, db: AsyncSession
) -> dict[str, NewsFeedStatsItem]:
    """Per-feed total and last-24h ingestion counts, keyed by feed id.

    Left-joins from NewsFeed so every feed appears even with zero
    entries -- func.count(NewsEntryModel.id) skips the resulting NULL row
    in that case, giving 0 rather than 1.
    """
    recent_case = case((NewsEntryModel.ingested_at >= cutoff, 1))
    stmt = (
        select(
            NewsFeed.id,
            func.count(NewsEntryModel.id),
            func.count(recent_case),
        )
        .outerjoin(NewsEntryModel, NewsEntryModel.news_feed_id == NewsFeed.id)
        .group_by(NewsFeed.id)
    )
    result = await db.execute(stmt)
    return {
        feed_id: NewsFeedStatsItem(total_ingested=total, ingested_last_24h=recent)
        for feed_id, total, recent in result.all()
    }
