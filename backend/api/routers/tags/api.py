import logging

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.taxonomy.service.tags import list_tags_with_category
from api.platform.database import get_db
from api.routers.tags.schemas import TagsOut

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("", status_code=200, response_model=TagsOut, operation_id="listTags")
async def get_tags(db: AsyncSession = Depends(get_db)):
    tags = await list_tags_with_category(db)
    return TagsOut(tags=tags)
