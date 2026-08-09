import logging
import uuid

import inngest
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import (
    NewsEntryItem,
    NewsSourceItem,
    count_news_entries_by_source_ids,
    insert_news_entries,
    insert_news_source,
    select_news_entries_by_source_ids,
    select_news_entry_ids_by_external_ids,
    select_news_sources,
)
from api.crud.users import select_user_news_sources
from api.inngest.client import get_inngest_client
from api.readers.rss_reader import RssNewsReader
from infrastructure.models.news import FeedType

logger = logging.getLogger(__name__)


async def ingest_news_entries(db: AsyncSession):
    news_sources = await select_news_sources(db)
    new_items = []
    for source in news_sources:
        logger.info("Ingesting news entries for news source: %s", source.name)
        reader = RssNewsReader(source.feed_url)
        news_items = [item async for item in reader.read()]
        new_items.extend(await insert_news_entries(news_items, source.id, db))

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
        # Tagging is a best-effort follow-on to ingestion, not part of its
        # contract -- if Inngest is unreachable (Dev Server not running
        # locally, Cloud outage in production), the entries stay untagged
        # but ingestion itself must still succeed.
        logger.exception(
            "Failed to send news/entries.ingested event for %d entries; "
            "they will not be tagged",
            len(entry_ids),
        )


async def list_news_sources(db: AsyncSession):
    return await select_news_sources(db)


async def register_news_source(
    name: str, feed_url: str, feed_type: FeedType, db: AsyncSession
) -> NewsSourceItem:
    return await insert_news_source(name, feed_url, feed_type, db)


async def list_news_for_user(
    user_id: uuid.UUID, limit: int, offset: int, db: AsyncSession
) -> tuple[list[NewsEntryItem], int]:
    subscribed_sources = await select_user_news_sources(user_id, db)
    source_ids = [source.id for source in subscribed_sources]

    total = await count_news_entries_by_source_ids(source_ids, db)
    items = await select_news_entries_by_source_ids(source_ids, limit, offset, db)

    return items, total
