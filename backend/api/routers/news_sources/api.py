import logging

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.routers.news_sources.schemas import NewsSourcesOut
from api.services.news import list_news_sources

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "", status_code=200, response_model=NewsSourcesOut, operation_id="listNewsSources"
)
async def get_news_sources(db: AsyncSession = Depends(get_db)):
    sources = await list_news_sources(db)
    return NewsSourcesOut(news_sources=sources)
