"""Reading every feed and storing new entries, then asking Inngest to process
them (`news/entries.ingested`: extraction, tagging, grouping)."""

import logging

import inngest
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.feeds import select_news_feeds
from api.platform.inngest_client import get_inngest_client
from api.platform.readers.rss_reader import RssNewsReader

logger = logging.getLogger(__name__)


async def ingest_news_entries(db: AsyncSession):
    news_feeds = await select_news_feeds(db)
    new_items = []
    for feed in news_feeds:
        logger.info("Ingesting news entries for news feed: %s", feed.name)
        reader = RssNewsReader(feed.feed_url)
        news_items = [item async for item in reader.read()]
        new_items.extend(await insert_news_entries(news_items, feed.id, db))

    if not new_items:
        return

    entry_ids = await select_news_entry_ids_by_external_ids(
        [item.external_id for item in new_items], db
    )
    try:
        await get_inngest_client().send(
            inngest.Event(name="news/entries.ingested", data={"entry_ids": entry_ids})
        )
    except Exception:
        logger.exception(
            "Failed to send news/entries.ingested event for %d entries; "
            "they will not be tagged",
            len(entry_ids),
        )
