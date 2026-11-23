import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.dependencies import get_current_user
from api.routers.stories.schemas import StoryExpandIn
from api.services.reader_events import StoryNotFoundError, record_story_expand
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
