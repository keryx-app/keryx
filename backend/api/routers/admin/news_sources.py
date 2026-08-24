import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.routers.admin.schemas import AdminNewsSourcesOut
from api.routers.news_sources.schemas import NewsSourceIn, NewsSourceOut
from api.services.news import (
    NewsSourceSortField,
    SortDirection,
    list_news_sources_with_stats,
    register_news_source,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "",
    status_code=200,
    response_model=AdminNewsSourcesOut,
    operation_id="adminListNewsSources",
)
async def get_news_sources(
    sort_by: NewsSourceSortField | None = Query(
        None, description="Sort news sources by an ingestion stat"
    ),
    sort_dir: SortDirection = Query(
        SortDirection.ASC, description="Sort direction, ignored when sort_by is unset"
    ),
    db: AsyncSession = Depends(get_db),
):
    sources = await list_news_sources_with_stats(db, sort_by=sort_by, sort_dir=sort_dir)
    return AdminNewsSourcesOut(news_sources=sources)


@router.post("", status_code=201, operation_id="createNewsSource")
async def create_news_source(
    news_source_in: NewsSourceIn, db: AsyncSession = Depends(get_db)
):
    created_news_source = await register_news_source(
        news_source_in.name, news_source_in.feed_url, news_source_in.feed_type, db
    )
    return NewsSourceOut(
        id=created_news_source.id,
        name=created_news_source.name,
        feed_url=created_news_source.feed_url,
        feed_type=created_news_source.feed_type,
    )
