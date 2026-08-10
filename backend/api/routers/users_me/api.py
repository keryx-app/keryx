import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.dependencies import get_current_user
from api.routers.users_me.schemas import (
    NewsSourceIdsIn,
    NewsSourcesOut,
    TagIdsIn,
    TagsOut,
)
from api.services.users import (
    UnknownNewsSourcesError,
    UnknownTagsError,
    list_selected_tags,
    list_subscribed_news_sources,
    subscribe_to_news_sources,
    subscribe_to_tags,
)
from infrastructure.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "/news-sources",
    status_code=200,
    response_model=NewsSourcesOut,
    operation_id="listMyNewsSources",
)
async def get_news_sources(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    sources = await list_subscribed_news_sources(user.id, db)
    return NewsSourcesOut(news_sources=sources)


@router.put(
    "/news-sources",
    status_code=200,
    response_model=NewsSourcesOut,
    operation_id="updateMyNewsSources",
)
async def update_news_sources(
    payload: NewsSourceIdsIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        sources = await subscribe_to_news_sources(user.id, payload.news_source_ids, db)
    except UnknownNewsSourcesError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return NewsSourcesOut(news_sources=sources)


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
