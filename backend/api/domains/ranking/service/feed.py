"""The reader's feed: the cached feed page, story markers, feed tags, and
rebuilding the cache after a settings change or login."""

import logging
import uuid
from datetime import UTC, datetime

import inngest
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.engagement.service.bookmarks import bookmarked_entry_ids
from api.domains.news.service.entries import attach_entities_to_entries
from api.domains.news.types import NewsEntryItem
from api.domains.ranking.crud.feed_updates import select_story_updates_by_ids
from api.domains.ranking.crud.user_feed import (
    count_user_feed_cache,
    rebuild_user_feed_cache,
    select_tag_counts_for_user_feed,
    select_user_feed_cache_page,
)
from api.domains.ranking.service.story_texts import request_story_texts
from api.domains.stories.service.breaking import actively_breaking_update_ids
from api.domains.stories.service.markers import StoryMarkerView, story_marker
from api.domains.stories.service.view import story_overviews, update_ids_of_entries
from api.domains.stories.types import StoryUpdateItem
from api.domains.users.service.entity_preferences import muted_entity_ids
from api.domains.users.service.feed_settings import get_feed_settings
from api.domains.users.service.users import muted_tag_ids
from api.platform.inngest_client import get_inngest_client
from infrastructure.models.news import Tag

logger = logging.getLogger(__name__)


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

    bookmarked_ids = await bookmarked_entry_ids(
        user_id, [entry.id for entry in all_entries], db
    )
    for entry in all_entries:
        entry.bookmarked = entry.id in bookmarked_ids

    await attach_entities_to_entries(all_entries, user_id, db)
    return items, total


async def _update_ids_of_items(
    items: list[StoryUpdateItem | NewsEntryItem], db: AsyncSession
) -> dict[str, str | None]:
    """Each feed item's story update id, keyed by the item's id: a group is
    its own update, a single article is looked up."""
    entry_ids = [item.id for item in items if isinstance(item, NewsEntryItem)]
    update_of = await update_ids_of_entries(entry_ids, db)
    return {
        item.id: item.id
        if isinstance(item, StoryUpdateItem)
        else update_of.get(item.id)
        for item in items
    }


async def feed_breaking_item_ids(
    user_id: uuid.UUID,
    items: list[StoryUpdateItem | NewsEntryItem],
    db: AsyncSession,
    now: datetime | None = None,
) -> set[str]:
    """The ids of the feed items to show as breaking news (KER-263): those
    whose story update is breaking and under 24 hours old, for a reader
    with Include breaking news on. Empty when it's off."""
    if not items:
        return set()
    settings = await get_feed_settings(user_id, db)
    if not settings.include_breaking_news:
        return set()
    update_ids = await _update_ids_of_items(items, db)
    breaking = await actively_breaking_update_ids(
        [u for u in update_ids.values() if u is not None],
        now or datetime.now(UTC),
        db,
    )
    return {item_id for item_id, u in update_ids.items() if u in breaking}


async def feed_story_markers(
    items: list[StoryUpdateItem | NewsEntryItem], db: AsyncSession
) -> dict[str, StoryMarkerView]:
    """The "part of a bigger story" marker (KER-232) of each feed item whose
    update belongs to a story with two or more updates, keyed by the item's
    id: the update id for a group, the article id for a single article. See
    `api.domains.stories.service.markers` for the rules."""
    update_ids = await _update_ids_of_items(items, db)
    overviews = await story_overviews(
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
    `FEED_TAG_FREQUENCY_WINDOW` items, see api.domains.ranking.crud.user_feed), ordered
    by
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
    onboarding, tag-, region- or entity-rule change (the
    `/users/me` router, after the `api.domains.users` call), and asynchronously, via
    Inngest, after each ingestion batch finishes tagging + grouping
    (api.inngest.functions).
    """
    muted_tags = await muted_tag_ids(user_id, db)
    muted_entities = await muted_entity_ids(user_id, db)
    await rebuild_user_feed_cache(
        user_id, muted_tags, muted_entities, FEED_CACHE_SIZE, db
    )


_SOURCE_HEALTH_RECENT_WINDOW_HOURS = 24


async def refresh_after_settings_change(user_id: uuid.UUID, db: AsyncSession) -> None:
    """After a tag, region, entity or mute change (and onboarding),
    synchronously: the feed, so the new settings show straight away. Then
    asks for text for the updates their Top stories now show
    (`api.domains.ranking.service.story_texts`)."""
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
