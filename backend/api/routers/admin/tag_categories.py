import logging

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.taxonomy.service.tags import (
    get_tag_category,
    list_tag_categories,
    modify_tag_category,
    register_tag_category,
    remove_tag_category,
)
from api.platform.database import get_db
from api.routers.admin.schemas import TagCategoriesOut, TagCategoryIn, TagCategoryOut

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "",
    status_code=200,
    response_model=TagCategoriesOut,
    operation_id="adminListTagCategories",
)
async def list_tag_categories_endpoint(db: AsyncSession = Depends(get_db)):
    categories = await list_tag_categories(db)
    return TagCategoriesOut(tag_categories=categories)


@router.get(
    "/{tag_category_id}",
    status_code=200,
    response_model=TagCategoryOut,
    operation_id="adminGetTagCategory",
)
async def get_tag_category_endpoint(
    tag_category_id: str, db: AsyncSession = Depends(get_db)
):
    return await get_tag_category(tag_category_id, db)


@router.post(
    "",
    status_code=201,
    response_model=TagCategoryOut,
    operation_id="adminCreateTagCategory",
)
async def create_tag_category(
    tag_category_in: TagCategoryIn, db: AsyncSession = Depends(get_db)
):
    return await register_tag_category(tag_category_in.name, db)


@router.put(
    "/{tag_category_id}",
    status_code=200,
    response_model=TagCategoryOut,
    operation_id="adminUpdateTagCategory",
)
async def update_tag_category(
    tag_category_id: str,
    tag_category_in: TagCategoryIn,
    db: AsyncSession = Depends(get_db),
):
    return await modify_tag_category(tag_category_id, tag_category_in.name, db)


@router.delete(
    "/{tag_category_id}",
    status_code=204,
    operation_id="adminDeleteTagCategory",
)
async def delete_tag_category(tag_category_id: str, db: AsyncSession = Depends(get_db)):
    await remove_tag_category(tag_category_id, db)
