"""Reading every feed and storing new entries, then asking Inngest to process
them (`news/entries.ingested`: extraction, tagging, grouping). Also fills in
the RSS summary of stored articles the feeds still list."""

import logging

import inngest
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
    update_missing_news_entry_summaries,
)
from api.domains.news.crud.feeds import select_news_feeds
from api.platform.inngest_client import get_inngest_client
from api.platform.readers.rss_reader import RssNewsItem, RssNewsReader

logger = logging.getLogger(__name__)


async def _read_feed(feed_url: str) -> list[RssNewsItem]:
    return [item async for item in RssNewsReader(feed_url).read()]


async def ingest_news_entries(db: AsyncSession):
    news_feeds = await select_news_feeds(db)
    new_items = []
    for feed in news_feeds:
        logger.info("Ingesting news entries for news feed: %s", feed.name)
        news_items = await _read_feed(feed.feed_url)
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


async def refresh_news_entry_summaries(db: AsyncSession) -> int:
    """Reads every feed and gives the articles they still list the summary
    they lack (KER-275: articles stored before summaries were kept). Feeds
    list about a day of articles, so older ones stay without. Returns how
    many articles got a summary."""
    summaries_by_url: dict[str, str] = {}
    for feed in await select_news_feeds(db):
        for item in await _read_feed(feed.feed_url):
            if item.summary:
                summaries_by_url.setdefault(item.link, item.summary)
    return await update_missing_news_entry_summaries(summaries_by_url, db)
