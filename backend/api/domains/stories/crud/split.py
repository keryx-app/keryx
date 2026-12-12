"""Reads and writes for splitting oversized stories (KER-291): which stories
are big enough to check, each one's updates with their articles' titles and
embeddings, and moving updates into a story of their own."""

import uuid
from collections import defaultdict
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.updates import refresh_story_activity
from api.domains.stories.types import SplitUpdateItem
from infrastructure.models.news import NewsEntryModel, Story, StoryUpdate

TITLES_PER_UPDATE = 3


async def select_stories_to_split(
    since: datetime, min_updates: int, db: AsyncSession
) -> list[str]:
    """Stories active since `since` with at least `min_updates` updates,
    biggest first."""
    stmt = (
        select(Story.id)
        .join(StoryUpdate, StoryUpdate.story_id == Story.id)
        .where(Story.last_activity_at >= since)
        .group_by(Story.id)
        .having(func.count(StoryUpdate.id) >= min_updates)
        .order_by(func.count(StoryUpdate.id).desc(), Story.id)
    )
    return list((await db.execute(stmt)).scalars().all())


async def select_split_updates(
    story_id: str, db: AsyncSession
) -> list[SplitUpdateItem]:
    """The story's updates oldest first (by first article), each with its
    `TITLES_PER_UPDATE` newest article titles and every article embedding.
    Updates without articles are left out."""
    updates = (
        await db.execute(
            select(
                StoryUpdate.id,
                StoryUpdate.tag_id,
                StoryUpdate.headline,
                StoryUpdate.first_entry_at,
            )
            .where(StoryUpdate.story_id == story_id)
            .order_by(StoryUpdate.first_entry_at, StoryUpdate.id)
        )
    ).all()
    if not updates:
        return []
    rows = (
        await db.execute(
            select(
                NewsEntryModel.story_update_id,
                NewsEntryModel.title,
                NewsEntryModel.embedding,
            )
            .where(NewsEntryModel.story_update_id.in_([u.id for u in updates]))
            .order_by(NewsEntryModel.date.desc(), NewsEntryModel.id)
        )
    ).all()
    titles: dict[str, list[str]] = defaultdict(list)
    embeddings: dict[str, list[list[float]]] = defaultdict(list)
    for update_id, title, embedding in rows:
        own = titles[update_id]
        if len(own) < TITLES_PER_UPDATE and title not in own:
            own.append(title)
        if embedding is not None:
            embeddings[update_id].append(list(embedding))
    return [
        SplitUpdateItem(
            id=update_id,
            tag_id=tag_id,
            headline=headline,
            first_entry_at=first_entry_at,
            article_titles=titles[update_id],
            embeddings=embeddings[update_id],
        )
        for update_id, tag_id, headline, first_entry_at in updates
        if titles[update_id]
    ]


async def move_updates_to_new_story(
    update_ids: list[str], tag_id: str, db: AsyncSession
) -> str:
    """Creates a story with `tag_id` and moves `update_ids` into it (they keep
    their ids, so feed rows and reader events still point at them). Refreshes
    the activity of the new story and of the stories they left, then
    commits. Bookmarks stay with the stories they were on. Returns the new
    story's id."""
    left_story_ids = list(
        (
            await db.execute(
                select(StoryUpdate.story_id)
                .where(StoryUpdate.id.in_(update_ids))
                .distinct()
            )
        )
        .scalars()
        .all()
    )
    story_id = str(uuid.uuid4())
    first_at = await db.scalar(
        select(func.min(StoryUpdate.first_entry_at)).where(
            StoryUpdate.id.in_(update_ids)
        )
    )
    await db.execute(
        pg_insert(Story).values(id=story_id, tag_id=tag_id, created_at=first_at)
    )
    await db.execute(
        update(StoryUpdate)
        .where(StoryUpdate.id.in_(update_ids))
        .values(story_id=story_id)
    )
    await refresh_story_activity([story_id, *left_story_ids], db)
    await db.commit()
    return story_id


async def clear_story_overview(story_id: str, db: AsyncSession) -> None:
    """Drops the story's TLDR and the update count it was written for, so the
    next overview writes it afresh (or leaves none below three updates)."""
    await db.execute(
        update(Story)
        .where(Story.id == story_id)
        .values(tldr=None, overview_update_count=None)
    )
    await db.commit()
