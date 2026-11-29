import enum
import logging
import uuid
from datetime import UTC, datetime, timedelta

import inngest
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.bookmarks import select_bookmarked_entry_ids_for_entries
from api.crud.entities import select_entities_with_rules_for_entries
from api.crud.entity_preferences import select_muted_entity_ids
from api.crud.news import (
    NewsEntryItem,
    NewsFeedItem,
    NewsFeedWithStatsItem,
    NewsSourceItem,
    count_news_entries_filtered,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
    select_news_entries_filtered,
    select_news_entry_ids_by_external_ids,
    select_news_feed_stats,
    select_news_feeds,
    select_news_source_by_name,
    update_news_source_is_paywalled,
)
from api.crud.stories import (
    StoryUpdateItem,
    select_story_overviews,
    select_story_update_ids_of_entries,
    select_story_updates_by_ids,
)
from api.crud.user_feed import (
    count_user_feed_cache,
    rebuild_user_feed_cache,
    select_tag_counts_for_user_feed,
    select_user_feed_cache_page,
)
from api.crud.users import select_muted_tag_ids
from api.inngest.client import get_inngest_client
from api.platform.readers.rss_reader import RssNewsReader
from api.services.story_markers import StoryMarkerView, story_marker
from api.services.story_texts import request_story_texts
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


async def attach_entities_to_entries(
    entries: list[NewsEntryItem], user_id: uuid.UUID, db: AsyncSession
) -> None:
    """Sets each entry's `entities_with_rules` to its entities and the
    reader's rule for each. One query for all of `entries`, so a feed page
    never costs a query per item."""
    if not entries:
        return
    entities_by_entry = await select_entities_with_rules_for_entries(
        [entry.id for entry in entries], user_id, db
    )
    for entry in entries:
        entry.entities_with_rules = entities_by_entry.get(entry.id, [])


async def list_news_for_user(
    user_id: uuid.UUID,
    limit: int,
    offset: int,
    db: AsyncSession,
    tag_id: str | None = None,
    hide_paywalled: bool = False,
) -> tuple[list[StoryUpdateItem | NewsEntryItem], int]:
    """A page of the reader's cached feed. Each item is a story update: one
    with several articles comes back as a `StoryUpdateItem` (rendered as a
    group), one with a single article as that article. With
    `hide_paywalled`, fully paywalled updates are skipped by the cache query
    and a mixed update loses just its paywalled articles."""
    total = await count_user_feed_cache(
        user_id, db, tag_id=tag_id, hide_paywalled=hide_paywalled
    )
    item_ids = await select_user_feed_cache_page(
        user_id, limit, offset, db, tag_id=tag_id, hide_paywalled=hide_paywalled
    )

    updates = await select_story_updates_by_ids(item_ids, user_id, db)
    updates_by_id = {story_update.id: story_update for story_update in updates}
    items: list[StoryUpdateItem | NewsEntryItem] = []
    all_entries: list[NewsEntryItem] = []
    for item_id in item_ids:
        story_update = updates_by_id.get(item_id)
        if story_update is None:
            # A cached id whose update has gone (merged or deleted since the
            # last rebuild): skip it rather than fail the page.
            continue
        if len(story_update.entries) == 1:
            items.append(story_update.entries[0])
        else:
            if hide_paywalled:
                story_update.entries = [
                    entry for entry in story_update.entries if not entry.is_paywalled
                ]
            items.append(story_update)
        all_entries.extend(story_update.entries)

    bookmarked_ids = await select_bookmarked_entry_ids_for_entries(
        user_id, [entry.id for entry in all_entries], db
    )
    for entry in all_entries:
        entry.bookmarked = entry.id in bookmarked_ids

    await attach_entities_to_entries(all_entries, user_id, db)
    return items, total


async def feed_story_markers(
    items: list[StoryUpdateItem | NewsEntryItem], db: AsyncSession
) -> dict[str, StoryMarkerView]:
    """The "part of a bigger story" marker (KER-232) of each feed item whose
    update belongs to a story with two or more updates, keyed by the item's
    id: the update id for a group, the article id for a single article. See
    `api.services.story_markers` for the rules."""
    entry_ids = [item.id for item in items if isinstance(item, NewsEntryItem)]
    update_of = await select_story_update_ids_of_entries(entry_ids, db)
    update_ids = {
        item.id: item.id
        if isinstance(item, StoryUpdateItem)
        else update_of.get(item.id)
        for item in items
    }
    overviews = await select_story_overviews(
        [u for u in update_ids.values() if u is not None], db
    )
    markers = {}
    for item_id, update_id in update_ids.items():
        marker = (
            story_marker(update_id, overviews.get(update_id)) if update_id else None
        )
        if marker is not None:
            markers[item_id] = marker
    return markers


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


FEED_CACHE_SIZE = 1000
"""How many of the reader's top-ranked stories the feed cache keeps. Readers
page down from the top and the tag pills read the first 500, so ranking
and storing the whole archive (60k+ rows) on every settings change only
made the request slow (KER-211)."""


async def refresh_feed_cache_for_user(user_id: uuid.UUID, db: AsyncSession) -> None:
    """Recomputes `user_id`'s complete ranked feed and replaces their
    `user_feed_items` cache rows with it. Called synchronously after an
    onboarding/tag-preference change (api.services.users) or a
    region-preference change (api.services.regions), an entity-rule change
    (api.services.entity_preferences), and asynchronously, via
    Inngest, after each ingestion batch finishes tagging + grouping
    (api.inngest.functions).
    """
    muted_tag_ids = await select_muted_tag_ids(user_id, db)
    muted_entity_ids = await select_muted_entity_ids(user_id, db)
    await rebuild_user_feed_cache(
        user_id, muted_tag_ids, muted_entity_ids, FEED_CACHE_SIZE, db
    )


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


async def refresh_after_settings_change(user_id: uuid.UUID, db: AsyncSession) -> None:
    """After a tag, region, entity or mute change (and onboarding),
    synchronously: the feed, so the new settings show straight away. Then
    asks for text for the updates their Top stories now show
    (`api.services.story_texts`)."""
    await refresh_feed_cache_for_user(user_id, db)
    await request_story_texts([user_id], db)


async def request_login_refresh(user_id: uuid.UUID) -> None:
    """Tells `refresh-user-feed-cache-on-login` (api.inngest.functions) to
    rebuild this user's feed. Not debounced, so a login
    always refreshes. Best-effort: a login must
    succeed even if Inngest is unreachable."""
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
