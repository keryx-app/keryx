import enum
import logging
import uuid
from datetime import UTC, datetime, timedelta

import inngest
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.bookmarks import select_bookmarked_entry_ids_for_entries
from api.crud.news import (
    NewsEntryItem,
    NewsFeedItem,
    NewsFeedWithStatsItem,
    NewsSourceItem,
    count_news_entries_filtered,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
    select_all_news_feed_item_ids,
    select_news_entries_by_ids,
    select_news_entries_filtered,
    select_news_entry_ids_by_external_ids,
    select_news_feed_stats,
    select_news_feeds,
    select_news_source_by_name,
    update_news_source_is_paywalled,
)
from api.crud.news_groups import NewsGroupItem, select_news_groups_by_ids
from api.crud.user_feed import (
    count_user_feed_cache,
    replace_user_feed_cache,
    select_tag_counts_for_user_feed,
    select_user_feed_cache_page,
)
from api.crud.users import select_muted_tag_ids
from api.crud.votes import select_votes_for_entries
from api.inngest.client import get_inngest_client
from api.readers.rss_reader import RssNewsReader
from infrastructure.models.news import FeedType, Tag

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


async def list_news_for_user(
    user_id: uuid.UUID,
    limit: int,
    offset: int,
    db: AsyncSession,
    tag_id: str | None = None,
    hide_paywalled: bool = False,
) -> tuple[list[NewsGroupItem | NewsEntryItem], int]:
    total = await count_user_feed_cache(
        user_id, db, tag_id=tag_id, hide_paywalled=hide_paywalled
    )
    item_ids = await select_user_feed_cache_page(
        user_id, limit, offset, db, tag_id=tag_id, hide_paywalled=hide_paywalled
    )

    groups = await select_news_groups_by_ids(item_ids, user_id, db)
    groups_by_id = {group.id: group for group in groups}
    standalone_ids = [item_id for item_id in item_ids if item_id not in groups_by_id]
    standalone_entries = await select_news_entries_by_ids(standalone_ids, db)
    standalone_by_id = {entry.id: entry for entry in standalone_entries}

    if hide_paywalled:
        for group in groups:
            group.entries = [entry for entry in group.entries if not entry.is_paywalled]

    all_entry_ids = [entry.id for entry in standalone_entries]
    for group in groups:
        all_entry_ids.extend(entry.id for entry in group.entries)
    votes = await select_votes_for_entries(user_id, all_entry_ids, db)
    bookmarked_ids = await select_bookmarked_entry_ids_for_entries(
        user_id, all_entry_ids, db
    )
    for entry in standalone_entries:
        entry.vote = votes.get(entry.id)
        entry.bookmarked = entry.id in bookmarked_ids
    for group in groups:
        for entry in group.entries:
            entry.vote = votes.get(entry.id)
            entry.bookmarked = entry.id in bookmarked_ids

    items: list[NewsGroupItem | NewsEntryItem] = [
        groups_by_id[item_id] if item_id in groups_by_id else standalone_by_id[item_id]
        for item_id in item_ids
    ]
    return items, total


async def list_feed_tags_for_user(user_id: uuid.UUID, db: AsyncSession) -> list[Tag]:
    """Tags present near the top of `user_id`'s feed (the first
    `FEED_TAG_FREQUENCY_WINDOW` items, see api.crud.user_feed), ordered by
    frequency (most items first, ties by title) -- backs the topic-filter
    pill row on the Recent News page, which shows only the first few.
    Counts drive the ordering in `select_tag_counts_for_user_feed` but are
    not exposed to callers here.
    """
    tag_counts = await select_tag_counts_for_user_feed(user_id, db)
    return [tag for tag, _count in tag_counts]


async def refresh_feed_cache_for_user(user_id: uuid.UUID, db: AsyncSession) -> None:
    """Recomputes `user_id`'s complete ranked feed and replaces their
    `user_feed_items` cache rows with it. Called synchronously after an
    onboarding/tag-preference change (api.services.users) or a
    region-preference change (api.services.regions), and asynchronously,
    via Inngest, after a vote and after each ingestion batch finishes
    tagging + grouping (api.inngest.functions).
    """
    muted_tag_ids = await select_muted_tag_ids(user_id, db)
    item_ids = await select_all_news_feed_item_ids(muted_tag_ids, user_id, db)
    await replace_user_feed_cache(user_id, item_ids, db)


async def list_news_entries_admin(
    tag_id: str | None,
    feed_id: str | None,
    uncategorized_only: bool,
    limit: int,
    offset: int,
    db: AsyncSession,
) -> tuple[list[NewsEntryItem], int]:
    if uncategorized_only and tag_id is not None:
        raise IncompatibleFilterError()

    total = await count_news_entries_filtered(tag_id, feed_id, uncategorized_only, db)
    items = await select_news_entries_filtered(
        tag_id, feed_id, uncategorized_only, limit, offset, db
    )
    return items, total


_SOURCE_HEALTH_RECENT_WINDOW_HOURS = 24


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


async def request_login_refresh(user_id: uuid.UUID) -> None:
    """Tells `refresh-user-feed-cache-on-login` (api.inngest.functions) to
    rebuild this user's feed and briefing draft. Not debounced, unlike the
    vote-triggered refresh, so a login always refreshes. Best-effort: a login
    must succeed even if Inngest is unreachable."""
    try:
        await get_inngest_client().send(
            inngest.Event(name="news/user.logged-in", data={"user_id": str(user_id)})
        )
    except Exception:
        logger.exception(
            "Failed to send news/user.logged-in event for user %s; "
            "their feed will not be refreshed until the next ingestion cycle",
            user_id,
        )


async def request_feed_cache_refresh(user_id: uuid.UUID) -> None:
    """Tells `refresh-user-feed-cache` (api.inngest.functions) to rebuild
    this user's `user_feed_items` cache in the background. Best-effort: if
    Inngest is unreachable, the caller (a vote) must still succeed --
    the user's feed simply stays as it was until the next ingestion-triggered
    refresh."""
    try:
        await get_inngest_client().send(
            inngest.Event(
                name="news/user-feed.invalidated", data={"user_id": str(user_id)}
            )
        )
    except Exception:
        logger.exception(
            "Failed to send news/user-feed.invalidated event for user %s; "
            "their feed cache will not be refreshed until the next "
            "ingestion cycle",
            user_id,
        )
