from datetime import datetime

from pydantic import BaseModel, ConfigDict

from api.routers.news.schemas import PaginationOut
from infrastructure.models.user import ReaderEventSource


class StoryExpandIn(BaseModel):
    source: ReaderEventSource


class StoryPageChipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str


class StoryPageArticleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    url: str
    date: datetime
    publisher: str
    is_paywalled: bool
    bookmarked: bool


class StoryPageUpdateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    headline: str
    summary: str | None
    summary_pending: bool
    first_entry_at: datetime
    latest_entry_at: datetime
    articles: list[StoryPageArticleOut]
    # Breaking news under 24 hours old, for a reader who includes it
    # (KER-264).
    is_breaking: bool


class StoryPageOut(BaseModel):
    """A story with its updates, oldest first."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str | None
    # 2-3 sentences on where the story stands; null below 3 updates.
    tldr: str | None
    update_count: int
    publisher_count: int
    latest_entry_at: datetime | None
    tags: list[StoryPageChipOut]
    regions: list[StoryPageChipOut]
    updates: list[StoryPageUpdateOut]
    bookmarked: bool


class StoryBookmarkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    story_id: str


class SavedStoryOut(BaseModel):
    """One of the reader's saved stories. `has_new_update`: one of its
    updates started after the reader last opened the story."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    latest_headline: str
    update_count: int
    latest_entry_at: datetime
    saved_at: datetime
    has_new_update: bool


class PaginatedSavedStoriesOut(BaseModel):
    items: list[SavedStoryOut]
    pagination: PaginationOut
