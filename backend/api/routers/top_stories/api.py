import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_user, get_current_user_id_for_stream
from api.domains.ranking.service.top_stories import get_top_stories
from api.domains.ranking.types import Period
from api.domains.stories.service.events import top_stories_events
from api.platform.database import get_db
from api.platform.pubsub import SSE_HEADERS
from api.routers.top_stories.schemas import TopStoriesOut
from infrastructure.models.user import User

router = APIRouter()


@router.get(
    "",
    status_code=200,
    response_model=TopStoriesOut,
    operation_id="listTopStories",
)
async def list_top_stories(
    period: Period = Query(Period.DAY),
    personalized: bool = Query(True),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """The reader's ranked top stories for the past day, week or month.
    With `personalized=false` they are ranked only by how widely they were
    covered; muted topics and entities are still left out."""
    top = await get_top_stories(user.id, period, db, personalized=personalized)
    return TopStoriesOut.model_validate(top, from_attributes=True)


@router.get("/subscribe", operation_id="subscribeToTopStoriesEvents")
async def subscribe_to_top_stories(
    _user_id: uuid.UUID = Depends(get_current_user_id_for_stream),
):
    """SSE on the shared `top-stories:events` channel (KER-236). Emits
    `top_stories.updated` with `{"update_ids": [...]}` when story updates get
    new summaries. Signed-in readers only."""
    return StreamingResponse(
        top_stories_events.stream(),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
