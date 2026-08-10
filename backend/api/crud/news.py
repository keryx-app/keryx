import logging
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.crud.tags import TagCategoryItem
from infrastructure.models.news import FeedType, NewsEntryModel, NewsSource, Tag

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


class NewsEntryTagItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    title: str
    category: TagCategoryItem


class NewsEntryItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    title: str
    url: str
    date: datetime
    external_id: str | None
    news_source: NewsSourceItem
    tag: NewsEntryTagItem | None = None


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


async def count_news_entries_by_source_ids(
    source_ids: list[str], db: AsyncSession
) -> int:
    if not source_ids:
        return 0

    stmt = (
        select(func.count())
        .select_from(NewsEntryModel)
        .where(NewsEntryModel.news_source_id.in_(source_ids))
    )
    result = await db.execute(stmt)
    return result.scalar_one()


async def select_news_entries_by_source_ids(
    source_ids: list[str], limit: int, offset: int, db: AsyncSession
) -> list[NewsEntryItem]:
    if not source_ids:
        return []

    stmt = (
        select(NewsEntryModel)
        .options(
            selectinload(NewsEntryModel.news_source),
            selectinload(NewsEntryModel.tags).selectinload(Tag.category),
        )
        .where(NewsEntryModel.news_source_id.in_(source_ids))
        .order_by(NewsEntryModel.date.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await db.execute(stmt)
    return [NewsEntryItem.model_validate(row[0]) for row in result.fetchall()]


async def count_news_entries_by_tag_ids(tag_ids: list[str], db: AsyncSession) -> int:
    if not tag_ids:
        return 0

    stmt = (
        select(func.count())
        .select_from(NewsEntryModel)
        .where(NewsEntryModel.tags.any(Tag.id.in_(tag_ids)))
    )
    result = await db.execute(stmt)
    return result.scalar_one()


async def select_news_entries_by_tag_ids(
    tag_ids: list[str], limit: int, offset: int, db: AsyncSession
) -> list[NewsEntryItem]:
    if not tag_ids:
        return []

    stmt = (
        select(NewsEntryModel)
        .options(
            selectinload(NewsEntryModel.news_source),
            selectinload(NewsEntryModel.tags).selectinload(Tag.category),
        )
        .where(NewsEntryModel.tags.any(Tag.id.in_(tag_ids)))
        .order_by(NewsEntryModel.date.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await db.execute(stmt)
    return [NewsEntryItem.model_validate(row[0]) for row in result.fetchall()]


async def select_news_entries_by_ids(
    entry_ids: list[str], db: AsyncSession
) -> list[NewsEntryItem]:
    if not entry_ids:
        return []

    stmt = (
        select(NewsEntryModel)
        .options(
            selectinload(NewsEntryModel.news_source),
            selectinload(NewsEntryModel.tags).selectinload(Tag.category),
        )
        .where(NewsEntryModel.id.in_(entry_ids))
    )
    result = await db.execute(stmt)
    return [NewsEntryItem.model_validate(row[0]) for row in result.fetchall()]


async def select_news_entry_ids_by_external_ids(
    external_ids: list[str], db: AsyncSession
) -> list[str]:
    if not external_ids:
        return []

    stmt = select(NewsEntryModel.id).where(NewsEntryModel.external_id.in_(external_ids))
    result = await db.execute(stmt)
    return [row[0] for row in result.fetchall()]
