import logging

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.news.service.tagging_health import unlink_tag_from_news_entries
from api.domains.taxonomy.service.tags import (
    get_tag,
    list_tags,
    modify_tag,
    register_tag,
    remove_tag,
)
from api.platform.database import get_db
from api.routers.admin.schemas import TagIn, TagOut, TagsOut

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "",
    status_code=200,
    response_model=TagsOut,
    operation_id="adminListTags",
)
async def list_tags_endpoint(db: AsyncSession = Depends(get_db)):
    tags = await list_tags(db)
    return TagsOut(tags=tags)


@router.get(
    "/{tag_id}",
    status_code=200,
    response_model=TagOut,
    operation_id="adminGetTag",
)
async def get_tag_endpoint(tag_id: str, db: AsyncSession = Depends(get_db)):
    return await get_tag(tag_id, db)


@router.post(
    "",
    status_code=201,
    response_model=TagOut,
    operation_id="adminCreateTag",
)
async def create_tag(tag_in: TagIn, db: AsyncSession = Depends(get_db)):
    return await register_tag(tag_in.title, tag_in.category_id, db)


@router.put(
    "/{tag_id}",
    status_code=200,
    response_model=TagOut,
    operation_id="adminUpdateTag",
)
async def update_tag(tag_id: str, tag_in: TagIn, db: AsyncSession = Depends(get_db)):
    return await modify_tag(tag_id, tag_in.title, tag_in.category_id, db)


@router.delete(
    "/{tag_id}",
    status_code=204,
    operation_id="adminDeleteTag",
)
async def delete_tag(tag_id: str, db: AsyncSession = Depends(get_db)):
    await remove_tag(tag_id, db, unlink_tag=unlink_tag_from_news_entries)
