"""Business logic for saving and clearing a news entry bookmark.

The crud layer (`api/crud/bookmarks.py`) will happily insert or delete any
bookmark; this layer adds the one rule the endpoints need: saving or
clearing a bookmark on a news entry id that doesn't exist is a
`NewsEntryNotFoundError` (-> 404) rather than a foreign-key IntegrityError
or a silent no-op. Unlike votes (api/services/votes.py), re-saving an
already-bookmarked entry is not an error -- a bookmark has no value to
conflict over, so a repeat POST just confirms the same end state.
"""

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.bookmarks import (
    BookmarkItem,
    count_bookmarks_for_user,
    delete_bookmark,
    insert_bookmark,
    select_bookmarked_entry_ids,
)
from api.crud.news import NewsEntryItem, news_entry_exists, select_news_entries_by_ids
from api.crud.votes import select_votes_for_entries
from api.services.news import SortDirection

logger = logging.getLogger(__name__)


class NewsEntryNotFoundError(ValueError):
    def __init__(self, news_entry_id: str):
        self.news_entry_id = news_entry_id
        super().__init__(f"News entry not found: {news_entry_id}")


async def add_bookmark(
    user_id: uuid.UUID, news_entry_id: str, db: AsyncSession
) -> BookmarkItem:
    if not await news_entry_exists(news_entry_id, db):
        raise NewsEntryNotFoundError(news_entry_id)
    return await insert_bookmark(user_id, news_entry_id, db)


async def remove_bookmark(
    user_id: uuid.UUID, news_entry_id: str, db: AsyncSession
) -> None:
    if not await news_entry_exists(news_entry_id, db):
        raise NewsEntryNotFoundError(news_entry_id)
    await delete_bookmark(user_id, news_entry_id, db)


async def list_bookmarked_news_for_user(
    user_id: uuid.UUID,
    limit: int,
    offset: int,
    db: AsyncSession,
    sort_dir: SortDirection = SortDirection.DESC,
) -> tuple[list[NewsEntryItem], int]:
    """A page of the user's bookmarked entries, ordered by when each was
    bookmarked (most recent first unless `sort_dir` is ascending), in the
    same `NewsEntryItem` shape `list_news_for_user` (api/services/news.py)
    produces -- so the router can hand it to the same response schema
    `GET /news` uses.
    """
    total = await count_bookmarks_for_user(user_id, db)
    entry_ids = await select_bookmarked_entry_ids(
        user_id, limit, offset, db, sort_dir=sort_dir
    )

    entries = await select_news_entries_by_ids(entry_ids, db)
    entries_by_id = {entry.id: entry for entry in entries}

    votes = await select_votes_for_entries(user_id, entry_ids, db)
    for entry in entries:
        entry.vote = votes.get(entry.id)
        entry.bookmarked = True

    items = [entries_by_id[entry_id] for entry_id in entry_ids]
    return items, total
