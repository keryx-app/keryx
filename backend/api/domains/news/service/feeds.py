"""News sources and feeds: registering them, and the admin feed list with
ingestion stats."""

import enum
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.news.crud.feeds import (
    insert_news_feed,
    insert_news_source,
    select_news_feed_stats,
    select_news_feeds,
    select_news_source_by_name,
    update_news_source_is_paywalled,
)
from api.domains.news.types import NewsFeedItem, NewsFeedWithStatsItem, NewsSourceItem
from infrastructure.models.news import FeedType

_SOURCE_HEALTH_RECENT_WINDOW_HOURS = 24


async def list_news_feeds(db: AsyncSession):
    return await select_news_feeds(db)


async def register_news_feed(
    name: str, feed_url: str, feed_type: FeedType, news_source_id: str, db: AsyncSession
) -> NewsFeedItem:
    return await insert_news_feed(name, feed_url, feed_type, news_source_id, db)


async def get_or_create_news_source(
    name: str, is_paywalled: bool, db: AsyncSession
) -> NewsSourceItem:
    existing = await select_news_source_by_name(name, db)
    if existing is not None:
        return existing
    return await insert_news_source(name, is_paywalled, db)


async def sync_news_source_is_paywalled(
    source: NewsSourceItem, is_paywalled: bool, db: AsyncSession
) -> NewsSourceItem:
    """Brings an already-existing source's `is_paywalled` in line with
    `is_paywalled` if it differs, otherwise returns it unchanged.

    Separate from `get_or_create_news_source`, which deliberately never
    touches an existing row's `is_paywalled` -- that function is also used
    wherever a source is looked up incidentally, where silently overwriting
    a manually-reviewed paywall flag (e.g. one set via the admin API) would
    be wrong. This is for callers -- today, only `scripts/seed_news_feeds.py`
    -- that treat their own input as the deliberate, authoritative value for
    that source.
    """
    if source.is_paywalled == is_paywalled:
        return source
    return await update_news_source_is_paywalled(source.id, is_paywalled, db)


class NewsFeedSortField(enum.StrEnum):
    """Which per-feed ingestion stat `list_news_feeds_with_stats` can
    sort by -- matches the attribute names on `NewsFeedStatsItem`, since
    `sort_by` is used directly as a `getattr` key below."""

    TOTAL_INGESTED = "total_ingested"
    INGESTED_LAST_24H = "ingested_last_24h"


class SortDirection(enum.StrEnum):
    ASC = "asc"
    DESC = "desc"


async def list_news_feeds_with_stats(
    db: AsyncSession,
    sort_by: NewsFeedSortField | None = None,
    sort_dir: SortDirection = SortDirection.ASC,
) -> list[NewsFeedWithStatsItem]:
    feeds = await select_news_feeds(db)
    cutoff = datetime.now(UTC) - timedelta(hours=_SOURCE_HEALTH_RECENT_WINDOW_HOURS)
    stats_by_feed_id = await select_news_feed_stats(cutoff, db)
    items = [
        NewsFeedWithStatsItem(
            id=feed.id,
            name=feed.name,
            feed_url=feed.feed_url,
            feed_type=feed.feed_type,
            stats=stats_by_feed_id[feed.id],
        )
        for feed in feeds
    ]
    if sort_by is not None:
        items.sort(
            key=lambda item: getattr(item.stats, sort_by),
            reverse=sort_dir == SortDirection.DESC,
        )
    return items
