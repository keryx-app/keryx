from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import create_news_items
from api.readers.rss_reader import RssNewsReader


# REUTERS RSS FEED
url = "https://news.google.com/rss/search?q=site%3Areuters.com&hl=en-US&gl=US&ceid=US%3Aen"


async def ingest_data(db: AsyncSession):
    reader = RssNewsReader(url)
    news_items = [item async for item in reader.read()]
    await create_news_items(news_items, db)
