from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.dependencies import get_current_user
from api.routers.top_stories.schemas import TopStoriesOut
from api.services.top_stories import Period, get_top_stories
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
