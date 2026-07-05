import logging

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import FeedType, NewsEntryModel, NewsSource

logger = logging.getLogger(__name__)


class NewsItem(BaseModel):
    title: str
    link: str
    pub_date: str
    external_id: str


class NewsSourceItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    name: str
    feed_url: str
    feed_type: FeedType


async def insert_news_entries(
    news_items: list[NewsItem], source_id: str, db: AsyncSession
) -> list[NewsItem]:
    if not news_items:
        return []

    items_by_external_id = {item.external_id: item for item in news_items}

    stmt = (
        insert(NewsEntryModel)
        .values(
            [
                {
                    "title": item.title,
                    "url": item.link,
                    "date": item.pub_date,
                    "external_id": item.external_id,
                    "news_source_id": source_id,
                }
                for item in news_items
            ]
        )
        .on_conflict_do_nothing(index_elements=["external_id"])
        .returning(NewsEntryModel.external_id)
    )
    result = await db.execute(stmt)
    await db.commit()

    created_items = [items_by_external_id[external_id] for (external_id,) in result]
    logger.info(
        "Created %d new news items (%d skipped due to existing external_id)",
        len(created_items),
        len(news_items) - len(created_items),
    )

    return created_items


async def select_news_sources(db: AsyncSession) -> list[NewsSourceItem]:
    q = select(NewsSource)
    result = await db.execute(q)
    return [NewsSourceItem.model_validate(row[0]) for row in result.fetchall()]


async def insert_news_source(
    name: str, feed_url: str, feed_type: FeedType, db: AsyncSession
) -> NewsSourceItem:
    stmt = (
        insert(NewsSource)
        .values(name=name, feed_url=feed_url, feed_type=feed_type)
        .returning(NewsSource)
    )
    result = await db.execute(stmt)
    await db.commit()
    created_source = result.fetchone()[0]
    return NewsSourceItem.model_validate(created_source)
