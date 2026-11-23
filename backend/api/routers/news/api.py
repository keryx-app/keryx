import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import NewsEntryItem
from api.crud.news_groups import NewsGroupItem
from api.database import get_db
from api.dependencies import PaginationParams, get_current_user
from api.routers.news.schemas import (
    BookmarkOut,
    EntryOpenIn,
    FeedItemOut,
    FeedTagsOut,
    NewsEntryFeedItemOut,
    NewsEntryTagOut,
    NewsGroupOut,
    PaginatedNewsOut,
    PaginationOut,
    VoteIn,
    VoteOut,
)
from api.services.bookmarks import (
    NewsEntryNotFoundError as BookmarkNotFoundError,
)
from api.services.bookmarks import (
    add_bookmark,
    list_bookmarked_news_for_user,
    remove_bookmark,
)
from api.services.news import (
    SortDirection,
    list_feed_tags_for_user,
    list_news_for_user,
)
from api.services.reader_events import (
    NewsEntryNotFoundError as EntryOpenNotFoundError,
)
from api.services.reader_events import record_entry_open
from api.services.votes import (
    NewsEntryNotFoundError as VoteNotFoundError,
)
from api.services.votes import (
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
    tag_id: str | None = Query(default=None),
    hide_paywalled: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items, total = await list_news_for_user(
        user.id,
        pagination.limit,
        pagination.offset,
        db,
        tag_id=tag_id,
        hide_paywalled=hide_paywalled,
    )
    return PaginatedNewsOut(
        items=[_to_feed_item_out(item) for item in items],
        pagination=PaginationOut(
            total=total, limit=pagination.limit, offset=pagination.offset
        ),
    )


@router.get(
    "/tags", status_code=200, response_model=FeedTagsOut, operation_id="listFeedTags"
)
async def get_feed_tags(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tags = await list_feed_tags_for_user(user.id, db)
    return FeedTagsOut(tags=[NewsEntryTagOut.model_validate(tag) for tag in tags])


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
    except VoteNotFoundError as exc:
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
    except VoteNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/bookmarks",
    status_code=200,
    response_model=PaginatedNewsOut,
    operation_id="listBookmarks",
)
async def list_bookmarks(
    pagination: PaginationParams = Depends(),
    sort_dir: SortDirection = Query(
        SortDirection.DESC, description="Order by when each entry was bookmarked"
    ),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items, total = await list_bookmarked_news_for_user(
        user.id, pagination.limit, pagination.offset, db, sort_dir=sort_dir
    )
    return PaginatedNewsOut(
        items=[NewsEntryFeedItemOut.model_validate(item) for item in items],
        pagination=PaginationOut(
            total=total, limit=pagination.limit, offset=pagination.offset
        ),
    )


@router.post(
    "/{news_entry_id}/bookmarks",
    status_code=201,
    response_model=BookmarkOut,
    operation_id="createBookmark",
)
async def create_bookmark(
    news_entry_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        bookmark = await add_bookmark(user.id, news_entry_id, db)
    except BookmarkNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return BookmarkOut(news_entry_id=bookmark.news_entry_id)


@router.delete(
    "/{news_entry_id}/bookmarks",
    status_code=204,
    operation_id="deleteBookmark",
)
async def delete_bookmark(
    news_entry_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        await remove_bookmark(user.id, news_entry_id, db)
    except BookmarkNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/{news_entry_id}/opens",
    status_code=204,
    operation_id="createEntryOpen",
)
async def create_entry_open(
    news_entry_id: str,
    body: EntryOpenIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        await record_entry_open(user.id, news_entry_id, body.source, db)
    except EntryOpenNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
