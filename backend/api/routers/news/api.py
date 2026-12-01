import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import PaginationParams, get_current_user
from api.domains.engagement.service.bookmarks import (
    add_bookmark,
    list_bookmarked_news_for_user,
    remove_bookmark,
)
from api.domains.engagement.service.errors import (
    NewsEntryNotFoundError as BookmarkNotFoundError,
)
from api.domains.engagement.service.errors import (
    NewsEntryNotFoundError as EntryOpenNotFoundError,
)
from api.domains.engagement.service.reader_events import record_entry_open
from api.domains.news.service.feeds import SortDirection
from api.domains.news.types import NewsEntryItem
from api.domains.ranking.service.feed import (
    feed_breaking_item_ids,
    feed_story_markers,
    list_feed_tags_for_user,
    list_news_for_user,
)
from api.domains.stories.service.markers import StoryMarkerView
from api.domains.stories.types import StoryUpdateItem
from api.domains.users.service.feed_settings import get_feed_settings
from api.platform.database import get_db
from api.routers.news.schemas import (
    BookmarkOut,
    EntryOpenIn,
    FeedItemOut,
    FeedStoryOut,
    FeedTagsOut,
    NewsEntryFeedItemOut,
    NewsEntryOut,
    NewsEntryTagOut,
    NewsGroupOut,
    PaginatedNewsOut,
    PaginationOut,
)
from infrastructure.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()


def _to_feed_item_out(
    item: StoryUpdateItem | NewsEntryItem,
    markers: dict[str, StoryMarkerView],
    breaking_ids: set[str],
) -> FeedItemOut:
    """A multi-article story update goes out as a `group` item, titled by
    its headline (or its top article's title while it has none), and a
    single-article one as an `entry` item. Either carries its story marker
    when it has one, and whether it's breaking news."""
    marker = markers.get(item.id)
    story = FeedStoryOut.model_validate(marker) if marker else None
    is_breaking = item.id in breaking_ids
    if isinstance(item, StoryUpdateItem):
        return NewsGroupOut(
            id=item.id,
            title=item.headline or item.entries[0].title,
            tag=NewsEntryTagOut.model_validate(item.tag),
            entries=[NewsEntryOut.model_validate(entry) for entry in item.entries],
            story=story,
            is_breaking=is_breaking,
        )
    out = NewsEntryFeedItemOut.model_validate(item)
    out.story = story
    out.is_breaking = is_breaking
    return out


@router.get(
    "", status_code=200, response_model=PaginatedNewsOut, operation_id="listNews"
)
async def get_news(
    pagination: PaginationParams = Depends(),
    tag_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    settings = await get_feed_settings(user.id, db)
    items, total = await list_news_for_user(
        user.id,
        pagination.limit,
        pagination.offset,
        db,
        tag_id=tag_id,
        hide_paywalled=settings.hide_paywalled,
    )
    markers = await feed_story_markers(items, db)
    breaking_ids = await feed_breaking_item_ids(user.id, items, db)
    return PaginatedNewsOut(
        items=[_to_feed_item_out(item, markers, breaking_ids) for item in items],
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
