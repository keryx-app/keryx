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
    NewsSource,
    StoryUpdate,
    Tag,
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
                {"user_id": user_id, "rank": rank, "story_update_id": item_id}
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
            ["user_id", "rank", "story_update_id"],
            select(
                literal(user_id, UserFeedItem.user_id.type),
                ranked.c.rank,
                ranked.c.item_key,
            ),
        )
    )
    await db.commit()


def _item_ids_for_tag(user_id: uuid.UUID, tag_id: str):
    """Cached item ids (story update ids, for `user_id`) whose update is
    tagged `tag_id`. Returns a `Select`, meant to be used inside
    `.in_(...)`."""
    return (
        select(UserFeedItem.story_update_id)
        .join(StoryUpdate, StoryUpdate.id == UserFeedItem.story_update_id)
        .where(UserFeedItem.user_id == user_id, StoryUpdate.tag_id == tag_id)
    )


def _fully_paywalled_item_ids(user_id: uuid.UUID):
    """Cached item ids (story update ids, for `user_id`) whose every article
    comes from a paywalled source. Returns a `Select`, meant to be used
    inside `.notin_(...)`, mirroring `_item_ids_for_tag` above. A mixed
    update (some paywalled, some free articles) is deliberately NOT included
    here -- it stays in the cache/pagination, and
    `api.services.news.list_news_for_user` strips just its paywalled
    articles out afterwards.
    """
    return (
        select(UserFeedItem.story_update_id)
        .join(
            NewsEntryModel,
            NewsEntryModel.story_update_id == UserFeedItem.story_update_id,
        )
        .join(NewsFeed, NewsFeed.id == NewsEntryModel.news_feed_id)
        .join(NewsSource, NewsSource.id == NewsFeed.news_source_id)
        .where(UserFeedItem.user_id == user_id)
        .group_by(UserFeedItem.story_update_id)
        .having(func.bool_and(NewsSource.is_paywalled))
    )


async def select_user_feed_cache_page(
    user_id: uuid.UUID,
    limit: int,
    offset: int,
    db: AsyncSession,
    tag_id: str | None = None,
    hide_paywalled: bool = False,
) -> list[str]:
    stmt = select(UserFeedItem.story_update_id).where(UserFeedItem.user_id == user_id)
    if tag_id is not None:
        stmt = stmt.where(
            UserFeedItem.story_update_id.in_(_item_ids_for_tag(user_id, tag_id))
        )
    if hide_paywalled:
        stmt = stmt.where(
            UserFeedItem.story_update_id.notin_(_fully_paywalled_item_ids(user_id))
        )
    stmt = stmt.order_by(UserFeedItem.rank).limit(limit).offset(offset)
    result = await db.execute(stmt)
    return [row.story_update_id for row in result.fetchall()]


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
        stmt = stmt.where(
            UserFeedItem.story_update_id.in_(_item_ids_for_tag(user_id, tag_id))
        )
    if hide_paywalled:
        stmt = stmt.where(
            UserFeedItem.story_update_id.notin_(_fully_paywalled_item_ids(user_id))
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
        stmt = stmt.where(UserFeedItem.story_update_id.notin_(item_ids))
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
    `user_id`'s feed cache, with how many of those items (story updates)
    carry each one, read from the update's own tag. Ordered by count
    descending, then tag title ascending (so ties are stable), so pill
    ordering can read straight off this list without any extra sorting.
    """
    item_tags = (
        select(UserFeedItem.story_update_id, StoryUpdate.tag_id.label("tag_id"))
        .join(StoryUpdate, StoryUpdate.id == UserFeedItem.story_update_id)
        .where(UserFeedItem.user_id == user_id, UserFeedItem.rank < window)
        .subquery()
    )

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
