from datetime import datetime

from pydantic import BaseModel, ConfigDict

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


class StoryPageOut(BaseModel):
    """A story with its updates, oldest first."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str | None
    update_count: int
    publisher_count: int
    latest_entry_at: datetime | None
    tags: list[StoryPageChipOut]
    regions: list[StoryPageChipOut]
    updates: list[StoryPageUpdateOut]
