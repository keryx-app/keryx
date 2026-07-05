import logging

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.routers.news_sources.schemas import NewsSourceIn, NewsSourceOut, NewsSourcesOut
from api.services.news import create_new_news_source, fetch_news_sources

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("", status_code=200, response_model=NewsSourcesOut)
async def get_news_sources(db: AsyncSession = Depends(get_db)):
    sources = await fetch_news_sources(db)
    return NewsSourcesOut(news_sources=sources)


@router.post("", status_code=201)
async def create_news_source(
    news_source_in: NewsSourceIn, db: AsyncSession = Depends(get_db)
):
    created_news_source = await create_new_news_source(
        news_source_in.name, news_source_in.feed_url, news_source_in.feed_type, db
    )
    return NewsSourceOut(
        name=created_news_source.name,
        feed_url=created_news_source.feed_url,
        feed_type=created_news_source.feed_type,
    )
