import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.news.service.feeds import (
    NewsFeedSortField,
    SortDirection,
    list_news_feeds_with_stats,
    register_news_feed,
)
from api.platform.database import get_db
from api.routers.admin.schemas import AdminNewsFeedsOut
from api.routers.news_feeds.schemas import NewsFeedIn, NewsFeedOut

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "",
    status_code=200,
    response_model=AdminNewsFeedsOut,
    operation_id="adminListNewsFeeds",
)
async def get_news_feeds(
    sort_by: NewsFeedSortField | None = Query(
        None, description="Sort news feeds by an ingestion stat"
    ),
    sort_dir: SortDirection = Query(
        SortDirection.ASC, description="Sort direction, ignored when sort_by is unset"
    ),
    db: AsyncSession = Depends(get_db),
):
    feeds = await list_news_feeds_with_stats(db, sort_by=sort_by, sort_dir=sort_dir)
    return AdminNewsFeedsOut(news_feeds=feeds)


@router.post("", status_code=201, operation_id="createNewsFeed")
async def create_news_feed(
    news_feed_in: NewsFeedIn, db: AsyncSession = Depends(get_db)
):
    created_news_feed = await register_news_feed(
        news_feed_in.name,
        news_feed_in.feed_url,
        news_feed_in.feed_type,
        news_feed_in.news_source_id,
        db,
    )
    return NewsFeedOut(
        id=created_news_feed.id,
        name=created_news_feed.name,
        feed_url=created_news_feed.feed_url,
        feed_type=created_news_feed.feed_type,
    )
