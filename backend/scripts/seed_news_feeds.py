"""Seed the database with the initial set of news feeds."""

import asyncio
import json
import logging
from pathlib import Path

from api.database import SessionLocal
from api.services.news import list_news_feeds, register_news_feed
from infrastructure.models.news import FeedType

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

NEWS_FEEDS_FILE = Path(__file__).parent / "data" / "news_feeds.json"


def load_news_feeds() -> list[dict]:
    with NEWS_FEEDS_FILE.open() as f:
        return json.load(f)


async def seed_news_feeds() -> None:
    news_feeds = load_news_feeds()

    async with SessionLocal() as db:
        existing_sources = await list_news_feeds(db)
        existing_feed_urls = {source.feed_url for source in existing_sources}

        for source in news_feeds:
            if source["feed_url"] in existing_feed_urls:
                logger.info("Skipping existing news feed: %s", source["name"])
                continue
            await register_news_feed(
                source["name"], source["feed_url"], FeedType(source["feed_type"]), db
            )
            logger.info("Created news feed: %s", source["name"])


def main() -> None:
    asyncio.run(seed_news_feeds())


if __name__ == "__main__":
    main()
