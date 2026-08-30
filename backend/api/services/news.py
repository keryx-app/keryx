import enum
import logging
import uuid
from datetime import UTC, datetime, timedelta

import inngest
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import (
    NewsEntryItem,
    NewsSourceItem,
    NewsSourceWithStatsItem,
    count_news_entries_excluding_tags,
    count_news_entries_filtered,
    insert_news_entries,
    insert_news_source,
    select_news_entries_excluding_tags,
    select_news_entries_filtered,
    select_news_entry_ids_by_external_ids,
    select_news_source_stats,
    select_news_sources,
)
from api.crud.users import select_muted_tag_ids
from api.crud.votes import select_votes_for_entries
from api.inngest.client import get_inngest_client
from api.readers.rss_reader import RssNewsReader
from infrastructure.models.news import FeedType

logger = logging.getLogger(__name__)


class IncompatibleFilterError(ValueError):
    """Raised when a caller asks for uncategorized-only entries and a
    specific tag at the same time -- an uncategorized entry has no tag by
    definition (see infrastructure.models.news.ClassificationStatus), so
    that combination can never match anything and almost certainly signals
    a caller bug rather than an intentionally empty result."""

    def __init__(self):
        super().__init__("uncategorized cannot be combined with tag_id")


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
    muted_tag_ids = await select_muted_tag_ids(user_id, db)

    total = await count_news_entries_excluding_tags(muted_tag_ids, db)
    items = await select_news_entries_excluding_tags(
        muted_tag_ids, user_id, limit, offset, db
    )

    votes = await select_votes_for_entries(user_id, [item.id for item in items], db)
    for item in items:
        item.vote = votes.get(item.id)

    return items, total


async def list_news_entries_admin(
    tag_id: str | None,
    source_id: str | None,
    uncategorized_only: bool,
    limit: int,
    offset: int,
    db: AsyncSession,
) -> tuple[list[NewsEntryItem], int]:
    if uncategorized_only and tag_id is not None:
        raise IncompatibleFilterError()

    total = await count_news_entries_filtered(tag_id, source_id, uncategorized_only, db)
    items = await select_news_entries_filtered(
        tag_id, source_id, uncategorized_only, limit, offset, db
    )
    return items, total


_SOURCE_HEALTH_RECENT_WINDOW_HOURS = 24


class NewsSourceSortField(enum.StrEnum):
    """Which per-source ingestion stat `list_news_sources_with_stats` can
    sort by -- matches the attribute names on `NewsSourceStatsItem`, since
    `sort_by` is used directly as a `getattr` key below."""

    TOTAL_INGESTED = "total_ingested"
    INGESTED_LAST_24H = "ingested_last_24h"


class SortDirection(enum.StrEnum):
    ASC = "asc"
    DESC = "desc"


async def list_news_sources_with_stats(
    db: AsyncSession,
    sort_by: NewsSourceSortField | None = None,
    sort_dir: SortDirection = SortDirection.ASC,
) -> list[NewsSourceWithStatsItem]:
    sources = await select_news_sources(db)
    cutoff = datetime.now(UTC) - timedelta(hours=_SOURCE_HEALTH_RECENT_WINDOW_HOURS)
    stats_by_source_id = await select_news_source_stats(cutoff, db)
    items = [
        NewsSourceWithStatsItem(
            id=source.id,
            name=source.name,
            feed_url=source.feed_url,
            feed_type=source.feed_type,
            stats=stats_by_source_id[source.id],
        )
        for source in sources
    ]
    if sort_by is not None:
        items.sort(
            key=lambda item: getattr(item.stats, sort_by),
            reverse=sort_dir == SortDirection.DESC,
        )
    return items
