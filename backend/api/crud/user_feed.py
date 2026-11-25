"""Data access for the precomputed per-user feed cache
(`user_feed_items` / `infrastructure.models.user.UserFeedItem`).
"""

import uuid

from sqlalchemy import delete, func, insert, literal, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.crud.news import build_ranked_feed_query
from infrastructure.models.news import (
    NewsEntryModel,
    NewsFeed,
    NewsGroup,
    NewsSource,
    Tag,
    news_entry_tags,
    news_group_entries,
)
from infrastructure.models.user import UserFeedItem


async def replace_user_feed_cache(
    user_id: uuid.UUID, item_ids: list[str], db: AsyncSession
) -> None:
    """Replaces every cached feed row for `user_id` with `item_ids`, in
    rank order, in one transaction -- concurrent readers see either the
    complete old set or the complete new set, never a partial one.
    """
    await db.execute(delete(UserFeedItem).where(UserFeedItem.user_id == user_id))
    if item_ids:
        await db.execute(
            insert(UserFeedItem),
            [
                {"user_id": user_id, "rank": rank, "item_id": item_id}
                for rank, item_id in enumerate(item_ids)
            ],
        )
    await db.commit()


async def rebuild_user_feed_cache(
    user_id: uuid.UUID,
    muted_tag_ids: list[str],
    muted_entity_ids: list[str],
    limit: int,
    db: AsyncSession,
) -> None:
    """Replaces the reader's cached feed with their top `limit` ranked items
    (`build_ranked_feed_query`), in one transaction. Ranks and writes in a
    single INSERT ... SELECT, so the ids never travel through Python
    (KER-211)."""
    ranked = build_ranked_feed_query(
        muted_tag_ids, user_id, muted_entity_ids, limit
    ).subquery()
    await db.execute(delete(UserFeedItem).where(UserFeedItem.user_id == user_id))
    await db.execute(
        insert(UserFeedItem).from_select(
            ["user_id", "rank", "item_id"],
            select(
                literal(user_id, UserFeedItem.user_id.type),
                ranked.c.rank,
                ranked.c.item_key,
            ),
        )
    )
    await db.commit()


def _item_ids_for_tag(user_id: uuid.UUID, tag_id: str):
    """Cached item ids (for `user_id`) whose tag is `tag_id` -- the same
    two-path resolution `select_tag_counts_for_user_feed` uses (`NewsGroup.
    tag_id` directly for a grouped item, the `news_entry_tags` join table
    for a standalone one), scoped to one tag instead of aggregated across
    all of them. Returns a `Select`, meant to be used inside `.in_(...)`.
    """
    group_items = (
        select(UserFeedItem.item_id)
        .join(NewsGroup, NewsGroup.id == UserFeedItem.item_id)
        .where(UserFeedItem.user_id == user_id, NewsGroup.tag_id == tag_id)
    )
    entry_items = (
        select(UserFeedItem.item_id)
        .join(
            news_entry_tags,
            news_entry_tags.c.news_entry_id == UserFeedItem.item_id,
        )
        .where(UserFeedItem.user_id == user_id, news_entry_tags.c.tag_id == tag_id)
    )
    return group_items.union_all(entry_items)


def _fully_paywalled_item_ids(user_id: uuid.UUID):
    """Cached item ids (for `user_id`) that are entirely paywalled -- a
    standalone entry whose feed's source is paywalled, or a group where
    every member entry's feed's source is paywalled. Returns a `Select`,
    meant to be used inside `.notin_(...)`, mirroring `_item_ids_for_tag`
    above. A mixed group (some paywalled, some free members) is
    deliberately NOT included here -- it stays in the cache/pagination,
    and `api.services.news.list_news_for_user` strips just its paywalled
    entries out of `group.entries` afterwards.
    """
    standalone_items = (
        select(UserFeedItem.item_id)
        .join(NewsEntryModel, NewsEntryModel.id == UserFeedItem.item_id)
        .join(NewsFeed, NewsFeed.id == NewsEntryModel.news_feed_id)
        .join(NewsSource, NewsSource.id == NewsFeed.news_source_id)
        .where(UserFeedItem.user_id == user_id, NewsSource.is_paywalled.is_(True))
    )
    group_items = (
        select(UserFeedItem.item_id)
        .join(NewsGroup, NewsGroup.id == UserFeedItem.item_id)
        .join(news_group_entries, news_group_entries.c.news_group_id == NewsGroup.id)
        .join(
            NewsEntryModel,
            NewsEntryModel.id == news_group_entries.c.news_entry_id,
        )
        .join(NewsFeed, NewsFeed.id == NewsEntryModel.news_feed_id)
        .join(NewsSource, NewsSource.id == NewsFeed.news_source_id)
        .where(UserFeedItem.user_id == user_id)
        .group_by(UserFeedItem.item_id)
        .having(func.bool_and(NewsSource.is_paywalled))
    )
    return standalone_items.union_all(group_items)


async def select_user_feed_cache_page(
    user_id: uuid.UUID,
    limit: int,
    offset: int,
    db: AsyncSession,
    tag_id: str | None = None,
    hide_paywalled: bool = False,
) -> list[str]:
    stmt = select(UserFeedItem.item_id).where(UserFeedItem.user_id == user_id)
    if tag_id is not None:
        stmt = stmt.where(UserFeedItem.item_id.in_(_item_ids_for_tag(user_id, tag_id)))
    if hide_paywalled:
        stmt = stmt.where(
            UserFeedItem.item_id.notin_(_fully_paywalled_item_ids(user_id))
        )
    stmt = stmt.order_by(UserFeedItem.rank).limit(limit).offset(offset)
    result = await db.execute(stmt)
    return [row.item_id for row in result.fetchall()]


async def count_user_feed_cache(
    user_id: uuid.UUID,
    db: AsyncSession,
    tag_id: str | None = None,
    hide_paywalled: bool = False,
) -> int:
    stmt = (
        select(func.count())
        .select_from(UserFeedItem)
        .where(UserFeedItem.user_id == user_id)
    )
    if tag_id is not None:
        stmt = stmt.where(UserFeedItem.item_id.in_(_item_ids_for_tag(user_id, tag_id)))
    if hide_paywalled:
        stmt = stmt.where(
            UserFeedItem.item_id.notin_(_fully_paywalled_item_ids(user_id))
        )
    result = await db.execute(stmt)
    return result.scalar_one()


async def count_user_feed_items_excluding(
    user_id: uuid.UUID, item_ids: list[str], db: AsyncSession
) -> int:
    """How many of the user's cached feed items are not in `item_ids`.
    Backs the briefing's "N more stories in All news"."""
    stmt = (
        select(func.count())
        .select_from(UserFeedItem)
        .where(UserFeedItem.user_id == user_id)
    )
    if item_ids:
        stmt = stmt.where(UserFeedItem.item_id.notin_(item_ids))
    result = await db.execute(stmt)
    return result.scalar_one()


FEED_TAG_FREQUENCY_WINDOW = 500
"""How many of the top-ranked feed-cache items `select_tag_counts_for_user_feed`
counts tags over -- the pill row reflects what's near the top of the feed, not
what's buried deep in it."""


async def select_tag_counts_for_user_feed(
    user_id: uuid.UUID,
    db: AsyncSession,
    window: int = FEED_TAG_FREQUENCY_WINDOW,
) -> list[tuple[Tag, int]]:
    """Distinct tags present in the first `window` items (by `rank`) of
    `user_id`'s feed cache, with how many of those items (groups or standalone
    entries) carry each one. `UserFeedItem.item_id` is an untyped id (see
    module docstring) -- a `NewsGroup.id` for a grouped item, a
    `NewsEntryModel.id` for a standalone one -- so this resolves each one
    against both tag sources (`NewsGroup.tag_id` directly, or the
    `news_entry_tags` join table) via `UNION ALL`: the two id spaces never
    overlap, so an item_id can only ever match one side. An untagged
    standalone entry matches neither side and is silently excluded.
    Ordered by count descending, then tag title ascending (so ties are
    stable), so pill ordering can read straight off this list without any
    extra sorting.
    """
    group_tags_stmt = (
        select(UserFeedItem.item_id, NewsGroup.tag_id.label("tag_id"))
        .join(NewsGroup, NewsGroup.id == UserFeedItem.item_id)
        .where(UserFeedItem.user_id == user_id, UserFeedItem.rank < window)
    )
    entry_tags_stmt = (
        select(UserFeedItem.item_id, news_entry_tags.c.tag_id.label("tag_id"))
        .join(
            news_entry_tags,
            news_entry_tags.c.news_entry_id == UserFeedItem.item_id,
        )
        .where(UserFeedItem.user_id == user_id, UserFeedItem.rank < window)
    )
    item_tags = group_tags_stmt.union_all(entry_tags_stmt).subquery()

    counts_stmt = select(item_tags.c.tag_id, func.count().label("item_count")).group_by(
        item_tags.c.tag_id
    )
    counts_result = await db.execute(counts_stmt)
    counts_by_tag_id = {row.tag_id: row.item_count for row in counts_result.all()}
    if not counts_by_tag_id:
        return []

    tags_stmt = (
        select(Tag)
        .options(selectinload(Tag.category))
        .where(Tag.id.in_(counts_by_tag_id.keys()))
    )
    tags_result = await db.execute(tags_stmt)
    tags_by_frequency = sorted(
        tags_result.scalars().all(),
        key=lambda tag: (-counts_by_tag_id[tag.id], tag.title),
    )
    return [(tag, counts_by_tag_id[tag.id]) for tag in tags_by_frequency]
