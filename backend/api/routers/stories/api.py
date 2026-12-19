import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import (
    PaginationParams,
    get_current_user,
    get_current_user_id_for_stream,
)
from api.domains.engagement.service.bookmarks import bookmarked_entry_ids
from api.domains.engagement.service.errors import StoryUpdateNotFoundError
from api.domains.engagement.service.reader_events import record_story_expand
from api.domains.stories.service.bookmarks import (
    StoryNotFoundError as StoryBookmarkNotFoundError,
)
from api.domains.stories.service.bookmarks import (
    list_saved_stories_for_user,
    mark_saved_story_seen,
    save_story,
    unsave_story,
)
from api.domains.stories.service.events import story_events
from api.domains.stories.service.pages import get_story_page
from api.platform.database import get_db
from api.platform.pubsub import SSE_HEADERS
from api.routers.news.schemas import PaginationOut
from api.routers.stories.schemas import (
    PaginatedSavedStoriesOut,
    SavedStoryOut,
    StoryBookmarkOut,
    StoryExpandIn,
    StoryPageOut,
)
from infrastructure.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/{item_id}/expands",
    status_code=204,
    operation_id="createStoryExpand",
)
async def create_story_expand(
    item_id: str,
    body: StoryExpandIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        await record_story_expand(user.id, item_id, body.source, db)
    except StoryUpdateNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# Declared before `GET /{story_id}`, which would otherwise match it.
@router.get(
    "/bookmarks",
    response_model=PaginatedSavedStoriesOut,
    operation_id="listStoryBookmarks",
)
async def list_story_bookmarks(
    pagination: PaginationParams = Depends(),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """The reader's saved stories, the most recently active first."""
    items, total = await list_saved_stories_for_user(
        user.id, pagination.limit, pagination.offset, db
    )
    return PaginatedSavedStoriesOut(
        items=[SavedStoryOut.model_validate(item) for item in items],
        pagination=PaginationOut(
            total=total, limit=pagination.limit, offset=pagination.offset
        ),
    )


@router.post(
    "/{story_id}/bookmarks",
    status_code=201,
    response_model=StoryBookmarkOut,
    operation_id="createStoryBookmark",
)
async def create_story_bookmark(
    story_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        bookmark = await save_story(user.id, story_id, db)
    except StoryBookmarkNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return StoryBookmarkOut(story_id=bookmark.story_id)


@router.delete(
    "/{story_id}/bookmarks",
    status_code=204,
    operation_id="deleteStoryBookmark",
)
async def delete_story_bookmark(
    story_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        await unsave_story(user.id, story_id, db)
    except StoryBookmarkNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/{story_id}/bookmarks/seen",
    status_code=204,
    operation_id="createStoryBookmarkSeen",
)
async def create_story_bookmark_seen(
    story_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Records that the reader opened a saved story, which clears its
    "new update" flag. Does nothing when they haven't saved it."""
    try:
        await mark_saved_story_seen(user.id, story_id, db)
    except StoryBookmarkNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/{story_id}",
    response_model=StoryPageOut,
    operation_id="getStory",
)
async def get_story(
    story_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """A story and its updates, for its landing page. Asks for any missing
    update summaries in the background."""
    page = await get_story_page(
        story_id, user.id, db, bookmarked_entry_ids=bookmarked_entry_ids
    )
    if page is None:
        raise HTTPException(status_code=404, detail="Story not found")
    return StoryPageOut.model_validate(page)


@router.get("/{story_id}/subscribe", operation_id="subscribeToStoryEvents")
async def subscribe_to_story(
    story_id: str, _user_id=Depends(get_current_user_id_for_stream)
):
    """SSE on the story's `story:{id}:events` channel (KER-233). Emits
    `story.updated` with `{"update_ids": [...]}` when its updates get new
    summaries. Signed-in readers only; the story itself is the same for
    everyone, so it isn't checked here."""
    return StreamingResponse(
        story_events(story_id).stream(),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
