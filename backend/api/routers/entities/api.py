import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_user
from api.domains.news.service.entity_search import search_entities
from api.platform.database import get_db
from api.routers.entities.schemas import EntitySearchOut, EntitySearchResultOut
from infrastructure.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "",
    status_code=200,
    response_model=EntitySearchOut,
    operation_id="searchEntities",
)
async def list_entities(
    q: str = Query(min_length=2, max_length=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items = await search_entities(q, db)
    return EntitySearchOut(
        entities=[EntitySearchResultOut.model_validate(item) for item in items]
    )
