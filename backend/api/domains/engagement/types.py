"""Plain data types returned by the engagement domain. No ORM objects: crud
maps rows into these, and callers (higher domains, routers) build on them."""

from datetime import datetime

from pydantic import BaseModel


class BookmarkItem(BaseModel):
    class Config:
        from_attributes = True

    news_entry_id: str
    created_at: datetime


class EntityOpenStatsRow(BaseModel):
    """One entity's open counts for one reader since a cutoff. See
    `select_entity_open_stats`."""

    entity_id: str
    opened_entries: int
    stories: int
    first_opened_at: datetime
    last_opened_at: datetime
    published_entries: int
