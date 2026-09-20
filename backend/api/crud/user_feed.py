"""Data access for the precomputed per-user feed cache
(`user_feed_items` / `infrastructure.models.user.UserFeedItem`).
"""

import uuid

from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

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


async def select_user_feed_cache_page(
    user_id: uuid.UUID, limit: int, offset: int, db: AsyncSession
) -> list[str]:
    stmt = (
        select(UserFeedItem.item_id)
        .where(UserFeedItem.user_id == user_id)
        .order_by(UserFeedItem.rank)
        .limit(limit)
        .offset(offset)
    )
    result = await db.execute(stmt)
    return [row.item_id for row in result.fetchall()]


async def count_user_feed_cache(user_id: uuid.UUID, db: AsyncSession) -> int:
    stmt = (
        select(func.count())
        .select_from(UserFeedItem)
        .where(UserFeedItem.user_id == user_id)
    )
    result = await db.execute(stmt)
    return result.scalar_one()
