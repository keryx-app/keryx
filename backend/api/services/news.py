import logging

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import (
    NewsSourceItem,
    insert_news_entries,
    insert_news_source,
    select_news_sources,
)
from api.readers.rss_reader import RssNewsReader
from infrastructure.models.news import FeedType

logger = logging.getLogger(__name__)


async def ingest_news_entries(db: AsyncSession):
    news_sources = await select_news_sources(db)
    for source in news_sources:
        logger.info("Ingesting news entries for news source: %s", source.name)
        reader = RssNewsReader(source.feed_url)
        news_items = [item async for item in reader.read()]
        await insert_news_entries(news_items, source.id, db)


async def list_news_sources(db: AsyncSession):
    return await select_news_sources(db)


async def register_news_source(
    name: str, feed_url: str, feed_type: FeedType, db: AsyncSession
) -> NewsSourceItem:
    return await insert_news_source(name, feed_url, feed_type, db)
