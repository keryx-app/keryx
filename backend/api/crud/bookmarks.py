"""Data-access layer for the `bookmarks` table.

At most one row per `(user_id, news_entry_id)` (the
`uq_bookmarks_user_id_news_entry_id` constraint). Unlike `votes`
(api/crud/votes.py), a bookmark carries no mutable value -- it is either
present or absent -- so `insert_bookmark` upserts by rewriting
`news_entry_id` to its own value on conflict, purely so `RETURNING` still
yields a row on a repeat call instead of nothing.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.user import Bookmark


class BookmarkItem(BaseModel):
    class Config:
        from_attributes = True

    news_entry_id: str
    created_at: datetime


async def select_bookmark(
    user_id: uuid.UUID, news_entry_id: str, db: AsyncSession
) -> BookmarkItem | None:
    """The user's bookmark on one entry, or `None` if they haven't saved it."""
    stmt = select(Bookmark).where(
        Bookmark.user_id == user_id, Bookmark.news_entry_id == news_entry_id
    )
    result = await db.execute(stmt)
    row = result.fetchone()
    return BookmarkItem.model_validate(row[0]) if row else None


async def insert_bookmark(
    user_id: uuid.UUID, news_entry_id: str, db: AsyncSession
) -> BookmarkItem:
    """Saves the entry for the user, or returns the existing bookmark
    unchanged if they had already saved it.
    """
    stmt = (
        insert(Bookmark)
        .values(user_id=user_id, news_entry_id=news_entry_id)
        .on_conflict_do_update(
            constraint="uq_bookmarks_user_id_news_entry_id",
            set_={"news_entry_id": news_entry_id},
        )
        .returning(Bookmark)
    )
    result = await db.execute(stmt)
    await db.commit()
    return BookmarkItem.model_validate(result.fetchone()[0])


async def delete_bookmark(
    user_id: uuid.UUID, news_entry_id: str, db: AsyncSession
) -> None:
    """Removes the user's bookmark on one entry.

    Idempotent: a no-op when the entry isn't bookmarked, so a retried
    DELETE converges on the same "no row" end state.
    """
    await db.execute(
        delete(Bookmark).where(
            Bookmark.user_id == user_id, Bookmark.news_entry_id == news_entry_id
        )
    )
    await db.commit()


async def select_bookmarked_entry_ids(
    user_id: uuid.UUID,
    limit: int,
    offset: int,
    db: AsyncSession,
    sort_dir: str = "desc",
) -> list[str]:
    """An ordered page of the user's bookmarked entry ids, by when each was
    bookmarked: most recent first by default, oldest first when `sort_dir`
    is `"asc"`."""
    order = (
        Bookmark.created_at.asc() if sort_dir == "asc" else Bookmark.created_at.desc()
    )
    stmt = (
        select(Bookmark.news_entry_id)
        .where(Bookmark.user_id == user_id)
        .order_by(order)
        .limit(limit)
        .offset(offset)
    )
    result = await db.execute(stmt)
    return [row[0] for row in result.fetchall()]


async def count_bookmarks_for_user(user_id: uuid.UUID, db: AsyncSession) -> int:
    stmt = select(func.count()).select_from(Bookmark).where(Bookmark.user_id == user_id)
    result = await db.execute(stmt)
    return result.scalar_one()


async def select_bookmarked_entry_ids_for_entries(
    user_id: uuid.UUID, news_entry_ids: list[str], db: AsyncSession
) -> set[str]:
    """The subset of `news_entry_ids` the user has bookmarked. Mirrors
    `select_votes_for_entries` (api/crud/votes.py) -- a membership set
    rather than a dict, since a bookmark carries no value beyond its own
    existence. No-ops to `set()` on an empty id list, like the other
    bulk-id functions in this package.
    """
    if not news_entry_ids:
        return set()
    stmt = select(Bookmark.news_entry_id).where(
        Bookmark.user_id == user_id, Bookmark.news_entry_id.in_(news_entry_ids)
    )
    result = await db.execute(stmt)
    return {row[0] for row in result.fetchall()}
