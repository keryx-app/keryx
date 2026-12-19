"""Saving stories (KER-241).

The crud layer (`api/domains/stories/crud/bookmarks.py`) inserts, deletes and stamps
any row; this layer adds the rule the endpoints need: acting on a story id
that doesn't exist is a `StoryNotFoundError` (-> 404), not a foreign-key
error or a silent no-op. Saving a saved story, unsaving an unsaved one, or
marking an unsaved story seen just confirms the same end state.

A saved story has a new update while one of its updates started after the
reader last opened it (`seen_at`). Opening its page calls
`mark_saved_story_seen`, which clears that.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.bookmarks import (
    count_story_bookmarks_for_user,
    delete_story_bookmark,
    insert_story_bookmark,
    select_bookmarked_story_ids_for_stories,
    select_saved_stories,
    update_story_bookmark_seen,
)
from api.domains.stories.crud.views import story_exists
from api.domains.stories.types import SavedStoryItem, StoryBookmarkItem
from api.platform.errors import NotFoundError


class StoryNotFoundError(NotFoundError):
    def __init__(self, story_id: str):
        self.story_id = story_id
        super().__init__(f"Story not found: {story_id}")


async def _require_story(story_id: str, db: AsyncSession) -> None:
    if not await story_exists(story_id, db):
        raise StoryNotFoundError(story_id)


async def save_story(
    user_id: uuid.UUID, story_id: str, db: AsyncSession
) -> StoryBookmarkItem:
    await _require_story(story_id, db)
    return await insert_story_bookmark(user_id, story_id, db)


async def unsave_story(user_id: uuid.UUID, story_id: str, db: AsyncSession) -> None:
    await _require_story(story_id, db)
    await delete_story_bookmark(user_id, story_id, db)


async def mark_saved_story_seen(
    user_id: uuid.UUID,
    story_id: str,
    db: AsyncSession,
    now: datetime | None = None,
) -> None:
    """Records that the reader opened the story, if they saved it."""
    await _require_story(story_id, db)
    await update_story_bookmark_seen(user_id, story_id, now or datetime.now(UTC), db)


async def list_saved_stories_for_user(
    user_id: uuid.UUID, limit: int, offset: int, db: AsyncSession
) -> tuple[list[SavedStoryItem], int]:
    """A page of the reader's saved stories, the most recently active
    first, and how many they've saved in all."""
    total = await count_story_bookmarks_for_user(user_id, db)
    items = await select_saved_stories(user_id, limit, offset, db)
    return items, total


async def bookmarked_story_ids(
    user_id: uuid.UUID, story_ids: list[str], db: AsyncSession
) -> set[str]:
    """Which of these stories the reader saved."""
    return await select_bookmarked_story_ids_for_stories(user_id, story_ids, db)
