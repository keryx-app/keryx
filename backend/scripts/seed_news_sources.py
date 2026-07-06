"""Seed the database with the initial set of news sources."""

import asyncio
import json
import logging
from pathlib import Path

from api.database import SessionLocal
from api.services.news import list_news_sources, register_news_source
from infrastructure.models.news import FeedType

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

NEWS_SOURCES_FILE = Path(__file__).parent / "data" / "news_sources.json"


def load_news_sources() -> list[dict]:
    with NEWS_SOURCES_FILE.open() as f:
        return json.load(f)


async def seed_news_sources() -> None:
    news_sources = load_news_sources()

    async with SessionLocal() as db:
        existing_sources = await list_news_sources(db)
        existing_feed_urls = {source.feed_url for source in existing_sources}

        for source in news_sources:
            if source["feed_url"] in existing_feed_urls:
                logger.info("Skipping existing news source: %s", source["name"])
                continue
            await register_news_source(
                source["name"], source["feed_url"], FeedType(source["feed_type"]), db
            )
            logger.info("Created news source: %s", source["name"])


def main() -> None:
    asyncio.run(seed_news_sources())


if __name__ == "__main__":
    main()
