"""Business logic for recording reader events: article opens and story
expands.

The crud layer (`api/domains/engagement/crud/reader_events.py`) stores events and drops
same-day repeats. This layer adds the endpoints' rules: an open on an
unknown news entry is `NewsEntryNotFoundError` and an expand on an unknown
story is `StoryUpdateNotFoundError` (both -> 404), rather than a foreign-key
IntegrityError or a row pointing at nothing. It also stamps each event with
the current UTC time, which decides the day the once-a-day rule uses.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.engagement.crud.reader_events import (
    insert_entry_open,
    insert_story_expand,
)
from api.domains.engagement.service.errors import (
    NewsEntryNotFoundError,
    StoryUpdateNotFoundError,
)
from api.domains.news.service.entries import entry_exists
from api.domains.stories.service.view import update_exists
from infrastructure.models.user import ReaderEventSource


async def record_entry_open(
    user_id: uuid.UUID,
    news_entry_id: str,
    source: ReaderEventSource,
    db: AsyncSession,
) -> None:
    if not await entry_exists(news_entry_id, db):
        raise NewsEntryNotFoundError(news_entry_id)
    await insert_entry_open(user_id, news_entry_id, source, datetime.now(UTC), db)


async def record_story_expand(
    user_id: uuid.UUID,
    item_id: str,
    source: ReaderEventSource,
    db: AsyncSession,
) -> None:
    if not await update_exists(item_id, db):
        raise StoryUpdateNotFoundError(item_id)
    await insert_story_expand(user_id, item_id, source, datetime.now(UTC), db)
