import logging

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.news.service.feeds import list_news_feeds
from api.platform.database import get_db
from api.routers.news_feeds.schemas import NewsFeedsOut

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "", status_code=200, response_model=NewsFeedsOut, operation_id="listNewsFeeds"
)
async def get_news_feeds(db: AsyncSession = Depends(get_db)):
    feeds = await list_news_feeds(db)
    return NewsFeedsOut(news_feeds=feeds)
