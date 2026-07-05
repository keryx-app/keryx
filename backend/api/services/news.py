from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import (
    NewsSourceItem,
    insert_news_entries,
    insert_news_source,
    select_news_sources,
)
from api.readers.rss_reader import RssNewsReader
from infrastructure.models.news import FeedType

# REUTERS RSS FEED
url = "https://news.google.com/rss/search?q=site%3Areuters.com&hl=en-US&gl=US&ceid=US%3Aen"


async def ingest_news_entries(news_source_id: str, db: AsyncSession):
    reader = RssNewsReader(url)
    news_items = [item async for item in reader.read()]
    await insert_news_entries(news_items, db)


async def list_news_sources(db: AsyncSession):
    return await select_news_sources(db)


async def register_news_source(
    name: str, feed_url: str, feed_type: FeedType, db: AsyncSession
) -> NewsSourceItem:
    return await insert_news_source(name, feed_url, feed_type, db)
