"""News entries: the admin entry list, fetching entries by id, and attaching a
reader's entity rules to entries."""

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.news.crud.entries import (
    count_entries_published_since,
    count_news_entries_filtered,
    news_entry_exists,
    select_news_entries_by_ids,
    select_news_entries_filtered,
)
from api.domains.news.crud.entry_entities import select_entities_with_rules_for_entries
from api.domains.news.types import NewsEntryItem
from api.platform.errors import InvalidInputError


class IncompatibleFilterError(InvalidInputError):
    """Raised when a caller asks for uncategorized-only entries and a
    specific tag at the same time -- an uncategorized entry has no tag by
    definition (see infrastructure.models.news.ClassificationStatus), so
    that combination can never match anything and almost certainly signals
    a caller bug rather than an intentionally empty result."""

    def __init__(self):
        super().__init__("uncategorized cannot be combined with tag_id")


async def attach_entities_to_entries(
    entries: list[NewsEntryItem], user_id: uuid.UUID, db: AsyncSession
) -> None:
    """Sets each entry's `entities_with_rules` to its entities and the
    reader's rule for each. One query for all of `entries`, so a feed page
    never costs a query per item."""
    if not entries:
        return
    entities_by_entry = await select_entities_with_rules_for_entries(
        [entry.id for entry in entries], user_id, db
    )
    for entry in entries:
        entry.entities_with_rules = entities_by_entry.get(entry.id, [])


async def list_news_entries_admin(
    tag_id: str | None,
    feed_id: str | None,
    uncategorized_only: bool,
    limit: int,
    offset: int,
    db: AsyncSession,
) -> tuple[list[NewsEntryItem], int]:
    if uncategorized_only and tag_id is not None:
        raise IncompatibleFilterError()

    total = await count_news_entries_filtered(tag_id, feed_id, uncategorized_only, db)
    items = await select_news_entries_filtered(
        tag_id, feed_id, uncategorized_only, limit, offset, db
    )
    return items, total


async def get_news_entries(
    entry_ids: list[str], db: AsyncSession
) -> list[NewsEntryItem]:
    """The entries with these ids, with their feed, source and tag loaded.
    Unknown ids are left out."""
    return await select_news_entries_by_ids(entry_ids, db)


async def entry_exists(entry_id: str, db: AsyncSession) -> bool:
    """Whether a news entry with this id exists."""
    return await news_entry_exists(entry_id, db)


async def count_entries_published_between(
    since: datetime, until: datetime, db: AsyncSession
) -> int:
    """How many entries have a published date at or after `since` and before
    `until`."""
    return await count_entries_published_since(since, until, db)
