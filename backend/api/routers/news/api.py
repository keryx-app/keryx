import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import NewsEntryItem
from api.crud.news_groups import NewsGroupItem
from api.database import get_db
from api.dependencies import PaginationParams, get_current_user
from api.routers.news.schemas import (
    FeedItemOut,
    NewsEntryFeedItemOut,
    NewsGroupOut,
    PaginatedNewsOut,
    PaginationOut,
    VoteIn,
    VoteOut,
)
from api.services.news import list_news_for_user
from api.services.votes import (
    NewsEntryNotFoundError,
    VoteAlreadyCastError,
    cast_vote,
    remove_vote,
)
from infrastructure.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()


def _to_feed_item_out(item: NewsGroupItem | NewsEntryItem) -> FeedItemOut:
    if isinstance(item, NewsGroupItem):
        return NewsGroupOut.model_validate(item)
    return NewsEntryFeedItemOut.model_validate(item)


@router.get(
    "", status_code=200, response_model=PaginatedNewsOut, operation_id="listNews"
)
async def get_news(
    pagination: PaginationParams = Depends(),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items, total = await list_news_for_user(
        user.id, pagination.limit, pagination.offset, db
    )
    return PaginatedNewsOut(
        items=[_to_feed_item_out(item) for item in items],
        pagination=PaginationOut(
            total=total, limit=pagination.limit, offset=pagination.offset
        ),
    )


@router.post(
    "/{news_entry_id}/vote",
    status_code=201,
    response_model=VoteOut,
    operation_id="castVote",
)
async def cast_news_vote(
    news_entry_id: str,
    payload: VoteIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        vote = await cast_vote(user.id, news_entry_id, payload.vote_type, db)
    except NewsEntryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except VoteAlreadyCastError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return VoteOut(news_entry_id=vote.news_entry_id, vote_type=vote.vote_type)


@router.delete(
    "/{news_entry_id}/vote",
    status_code=204,
    operation_id="deleteVote",
)
async def delete_news_vote(
    news_entry_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        await remove_vote(user.id, news_entry_id, db)
    except NewsEntryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
