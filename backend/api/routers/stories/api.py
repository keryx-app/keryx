import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.dependencies import get_current_user, get_current_user_id_for_stream
from api.routers.stories.schemas import StoryExpandIn, StoryPageOut
from api.services.pubsub import SSE_HEADERS, stream_story_events
from api.services.reader_events import StoryNotFoundError, record_story_expand
from api.services.story_pages import get_story_page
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
    except StoryNotFoundError as exc:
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
    page = await get_story_page(story_id, user.id, db)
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
        stream_story_events(story_id),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
