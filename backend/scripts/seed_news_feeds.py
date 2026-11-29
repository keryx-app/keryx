"""Seed the database with the initial set of news feeds."""

import asyncio
import json
import logging
from pathlib import Path

from api.domains.news.service.feeds import (
    get_or_create_news_source,
    list_news_feeds,
    register_news_feed,
    sync_news_source_is_paywalled,
)
from api.platform.database import SessionLocal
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
        existing_feeds = await list_news_feeds(db)
        existing_feed_urls = {feed.feed_url for feed in existing_feeds}

        for feed in news_feeds:
            is_paywalled = feed.get("is_paywalled", False)
            # Runs even for a feed skipped below as already-existing: the
            # news_sources table (and this feed's source) can already be
            # populated by infrastructure/alembic/versions/
            # 31f60e7aff98_add_news_source_table.py's migration backfill,
            # which seeds every source as is_paywalled=false -- without
            # this, a source already present from that backfill would
            # never pick up news_feeds.json's is_paywalled flag.
            news_source = await get_or_create_news_source(
                feed["source"], is_paywalled, db
            )
            news_source = await sync_news_source_is_paywalled(
                news_source, is_paywalled, db
            )

            if feed["feed_url"] in existing_feed_urls:
                logger.info("Skipping existing news feed: %s", feed["name"])
                continue

            await register_news_feed(
                feed["name"],
                feed["feed_url"],
                FeedType(feed["feed_type"]),
                news_source.id,
                db,
            )
            logger.info(
                "Created news feed: %s (source: %s)", feed["name"], feed["source"]
            )


def main() -> None:
    asyncio.run(seed_news_feeds())


if __name__ == "__main__":
    main()
