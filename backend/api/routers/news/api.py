import logging

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.dependencies import PaginationParams, get_current_user
from api.routers.news.schemas import PaginatedNewsOut, PaginationOut
from api.services.news import list_news_for_user
from infrastructure.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "", status_code=200, response_model=PaginatedNewsOut, operation_id="listNews"
)
async def get_news(
    pagination: PaginationParams = Depends(),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items, total = await list_news_for_user(
        user.id, pagination.limit, pagination.offset, db
    )
    return PaginatedNewsOut(
        items=items,
        pagination=PaginationOut(
            total=total, limit=pagination.limit, offset=pagination.offset
        ),
    )
