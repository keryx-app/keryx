from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import (
    NewsSourceItem,
    create_news_items,
    create_news_source,
    get_filtered_news_sources,
)
from api.readers.rss_reader import RssNewsReader
from infrastructure.models.news import FeedType

# REUTERS RSS FEED
url = "https://news.google.com/rss/search?q=site%3Areuters.com&hl=en-US&gl=US&ceid=US%3Aen"


async def ingest_data(news_source_id: str, db: AsyncSession):
    reader = RssNewsReader(url)
    news_items = [item async for item in reader.read()]
    await create_news_items(news_items, db)


async def fetch_news_sources(db: AsyncSession):
    return await get_filtered_news_sources(db)


async def create_new_news_source(
    name: str, feed_url: str, feed_type: FeedType, db: AsyncSession
) -> NewsSourceItem:
    return await create_news_source(name, feed_url, feed_type, db)
