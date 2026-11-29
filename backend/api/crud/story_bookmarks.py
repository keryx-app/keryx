"""Data-access layer for the `story_bookmarks` table (KER-240).

At most one row per `(user_id, story_id)`. Besides being present or absent,
a row holds `seen_at`: when the reader last opened the story's page. A
saved story has a new update when one of its updates started after it.

Stories change shape: they merge, and their articles move into other
stories' updates, leaving them empty and deleted. `move_story_bookmarks`
keeps a reader's bookmark on the story that took over (see
`api.crud.stories`), so the cascade only removes bookmarks of stories that
are deleted outright.
"""

import uuid
from collections import defaultdict
from datetime import datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy import String, cast, delete, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import NewsEntryModel, Story, StoryUpdate
from infrastructure.models.user import StoryBookmark


class StoryBookmarkItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    story_id: str
    created_at: datetime
    seen_at: datetime


class SavedStoryItem(BaseModel):
    """One row of a reader's saved stories list."""

    id: str
    # The story's title, else its latest update's headline.
    title: str
    # The latest update's headline, else its newest article's title.
    latest_headline: str
    update_count: int
    latest_entry_at: datetime
    saved_at: datetime
    # An update of the story started after the reader last opened it.
    has_new_update: bool


async def select_story_bookmark(
    user_id: uuid.UUID, story_id: str, db: AsyncSession
) -> StoryBookmarkItem | None:
    """The reader's bookmark on one story, or `None` if they haven't saved it."""
    row = (
        await db.execute(
            select(StoryBookmark).where(
                StoryBookmark.user_id == user_id, StoryBookmark.story_id == story_id
            )
        )
    ).scalar_one_or_none()
    return StoryBookmarkItem.model_validate(row) if row else None


async def insert_story_bookmark(
    user_id: uuid.UUID, story_id: str, db: AsyncSession
) -> StoryBookmarkItem:
    """Saves the story for the reader, or returns the existing bookmark
    unchanged (`seen_at` included) if they had already saved it."""
    stmt = (
        insert(StoryBookmark)
        .values(user_id=user_id, story_id=story_id)
        .on_conflict_do_update(
            constraint="uq_story_bookmarks_user_id_story_id",
            set_={"story_id": story_id},
        )
        .returning(StoryBookmark)
    )
    result = await db.execute(stmt)
    await db.commit()
    return StoryBookmarkItem.model_validate(result.scalar_one())


async def delete_story_bookmark(
    user_id: uuid.UUID, story_id: str, db: AsyncSession
) -> None:
    """Removes the reader's bookmark on one story. A no-op when it isn't
    saved."""
    await db.execute(
        delete(StoryBookmark).where(
            StoryBookmark.user_id == user_id, StoryBookmark.story_id == story_id
        )
    )
    await db.commit()


async def update_story_bookmark_seen(
    user_id: uuid.UUID, story_id: str, seen_at: datetime, db: AsyncSession
) -> None:
    """Sets when the reader last opened a saved story. A no-op when it isn't
    saved."""
    await db.execute(
        update(StoryBookmark)
        .where(StoryBookmark.user_id == user_id, StoryBookmark.story_id == story_id)
        .values(seen_at=seen_at)
    )
    await db.commit()


async def select_bookmarked_story_ids_for_stories(
    user_id: uuid.UUID, story_ids: list[str], db: AsyncSession
) -> set[str]:
    """The subset of `story_ids` the reader has saved. `set()` for no ids."""
    if not story_ids:
        return set()
    rows = await db.execute(
        select(StoryBookmark.story_id).where(
            StoryBookmark.user_id == user_id, StoryBookmark.story_id.in_(story_ids)
        )
    )
    return set(rows.scalars().all())


async def count_story_bookmarks_for_user(user_id: uuid.UUID, db: AsyncSession) -> int:
    stmt = (
        select(func.count())
        .select_from(StoryBookmark)
        .where(StoryBookmark.user_id == user_id)
    )
    return (await db.execute(stmt)).scalar_one()


async def select_saved_stories(
    user_id: uuid.UUID, limit: int, offset: int, db: AsyncSession
) -> list[SavedStoryItem]:
    """A page of the reader's saved stories, the most recently active first
    (ties by story id). A story without any article is left out, which
    can't normally happen: empty updates and stories are deleted."""
    saved = (
        await db.execute(
            select(
                Story.id, Story.title, StoryBookmark.created_at, StoryBookmark.seen_at
            )
            .join(Story, Story.id == StoryBookmark.story_id)
            .where(StoryBookmark.user_id == user_id)
            .order_by(Story.last_activity_at.desc(), Story.id)
            .limit(limit)
            .offset(offset)
        )
    ).all()
    if not saved:
        return []

    rows = (
        await db.execute(
            select(
                StoryUpdate.story_id,
                StoryUpdate.id,
                StoryUpdate.headline,
                StoryUpdate.first_entry_at,
                StoryUpdate.latest_entry_at,
                NewsEntryModel.title,
            )
            .join(NewsEntryModel, NewsEntryModel.story_update_id == StoryUpdate.id)
            .where(StoryUpdate.story_id.in_([story_id for story_id, *_ in saved]))
            .order_by(NewsEntryModel.date.desc(), NewsEntryModel.id)
        )
    ).all()
    # story id -> update id -> (headline, first_entry_at, latest_entry_at).
    # Rows come newest article first, so the first title seen per update is
    # its newest article's.
    updates: dict[str, dict[str, tuple[str, datetime, datetime]]] = defaultdict(dict)
    for story_id, update_id, headline, first_at, latest_at, title in rows:
        updates[story_id].setdefault(
            update_id, (headline or title, first_at, latest_at)
        )

    items = []
    for story_id, title, saved_at, seen_at in saved:
        story_updates = updates.get(story_id)
        if not story_updates:
            continue
        # The latest update, as `select_latest_story_update` picks it: the
        # newest `latest_entry_at`, ties to the lowest id (`max` keeps the
        # first of equal keys, and the ids are sorted).
        latest_headline, _, latest_entry_at = max(
            (story_updates[uid] for uid in sorted(story_updates)),
            key=lambda u: u[2],
        )
        items.append(
            SavedStoryItem(
                id=story_id,
                title=title or latest_headline,
                latest_headline=latest_headline,
                update_count=len(story_updates),
                latest_entry_at=latest_entry_at,
                saved_at=saved_at,
                has_new_update=any(
                    first_at > seen_at for _, first_at, _ in story_updates.values()
                ),
            )
        )
    return items


async def move_story_bookmarks(
    target_story_id: str, from_story_ids: list[str], db: AsyncSession
) -> None:
    """Moves the bookmarks on `from_story_ids` to `target_story_id`, for
    stories whose updates or articles are moving into it. A reader with
    several of these bookmarks, or one already on the target, keeps a
    single bookmark with the earliest save time and the earliest `seen_at`,
    so nothing new in the combined story is hidden. Doesn't commit: the
    caller moves the stories in the same transaction."""
    from_story_ids = [sid for sid in from_story_ids if sid != target_story_id]
    if not from_story_ids:
        return
    moved = (
        select(
            cast(func.gen_random_uuid(), String),
            StoryBookmark.user_id,
            literal(target_story_id, String),
            func.min(StoryBookmark.created_at),
            func.min(StoryBookmark.seen_at),
        )
        .where(StoryBookmark.story_id.in_(from_story_ids))
        .group_by(StoryBookmark.user_id)
    )
    stmt = insert(StoryBookmark).from_select(
        ["id", "user_id", "story_id", "created_at", "seen_at"], moved
    )
    await db.execute(
        stmt.on_conflict_do_update(
            constraint="uq_story_bookmarks_user_id_story_id",
            set_={
                "created_at": func.least(
                    StoryBookmark.created_at, stmt.excluded.created_at
                ),
                "seen_at": func.least(StoryBookmark.seen_at, stmt.excluded.seen_at),
            },
        )
    )
    await db.execute(
        delete(StoryBookmark).where(StoryBookmark.story_id.in_(from_story_ids))
    )
