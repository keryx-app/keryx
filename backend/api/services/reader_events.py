"""Business logic for recording reader events: article opens and story
expands.

The crud layer (`api/crud/reader_events.py`) stores events and drops
same-day repeats. This layer adds the endpoints' rules: an open on an
unknown news entry is `NewsEntryNotFoundError` and an expand on an unknown
story is `StoryNotFoundError` (both -> 404), rather than a foreign-key
IntegrityError or a row pointing at nothing. It also stamps each event with
the current UTC time, which decides the day the once-a-day rule uses.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.reader_events import insert_entry_open, insert_story_expand
from api.domains.news.crud.entries import news_entry_exists
from api.domains.stories.crud.views import story_update_exists
from infrastructure.models.user import ReaderEventSource


class NewsEntryNotFoundError(ValueError):
    def __init__(self, news_entry_id: str):
        self.news_entry_id = news_entry_id
        super().__init__(f"News entry not found: {news_entry_id}")


class StoryNotFoundError(ValueError):
    def __init__(self, item_id: str):
        self.item_id = item_id
        super().__init__(f"Story not found: {item_id}")


async def record_entry_open(
    user_id: uuid.UUID,
    news_entry_id: str,
    source: ReaderEventSource,
    db: AsyncSession,
) -> None:
    if not await news_entry_exists(news_entry_id, db):
        raise NewsEntryNotFoundError(news_entry_id)
    await insert_entry_open(user_id, news_entry_id, source, datetime.now(UTC), db)


async def record_story_expand(
    user_id: uuid.UUID,
    item_id: str,
    source: ReaderEventSource,
    db: AsyncSession,
) -> None:
    if not await story_update_exists(item_id, db):
        raise StoryNotFoundError(item_id)
    await insert_story_expand(user_id, item_id, source, datetime.now(UTC), db)
