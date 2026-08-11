import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.dependencies import get_current_user
from api.routers.users_me.schemas import TagIdsIn, TagsOut
from api.services.users import UnknownTagsError, list_selected_tags, subscribe_to_tags
from infrastructure.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "/tags",
    status_code=200,
    response_model=TagsOut,
    operation_id="listMyTags",
)
async def get_selected_tags(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    tags = await list_selected_tags(user.id, db)
    return TagsOut(tags=tags)


@router.put(
    "/tags",
    status_code=200,
    response_model=TagsOut,
    operation_id="updateMyTags",
)
async def update_selected_tags(
    payload: TagIdsIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        tags = await subscribe_to_tags(user.id, payload.tag_ids, db)
    except UnknownTagsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return TagsOut(tags=tags)
