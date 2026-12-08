from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TopStoryTagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str


class TopStoryRegionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str


class TopStoryMatchedOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    tags: list[str]
    regions: list[str]
    entities: list[str]


class TopStoryArticleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str = Field(validation_alias="entry_id")
    title: str
    url: str
    date: datetime
    publisher: str
    is_paywalled: bool


class TopStoryPeriodUpdateOut(BaseModel):
    """One of the story's updates with articles inside the period."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    headline: str
    summary: str | None
    date: datetime
    publisher_count: int


class TopStoryEarlierUpdateOut(BaseModel):
    """One of the story's updates from before the period."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    headline: str
    date: datetime


class TopStoryItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    candidate_id: str
    story_id: str
    rank: int
    title: str
    tldr: str | None
    headline: str | None
    summary: str | None
    first_seen_at: datetime
    last_updated_at: datetime
    tags: list[TopStoryTagOut]
    regions: list[TopStoryRegionOut]
    matched: TopStoryMatchedOut
    publishers: list[str]
    publisher_count: int
    bookmarked: bool
    # Breaking news under 24 hours old, for a reader who includes it
    # (KER-264).
    is_breaking: bool
    is_paywalled: bool
    representative_entry_id: str
    articles: list[TopStoryArticleOut]
    update_count: int
    period_updates: list[TopStoryPeriodUpdateOut]
    earlier_updates: list[TopStoryEarlierUpdateOut]


class TopStoriesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    period: Literal["day", "week", "month"]
    window_start: datetime
    window_end: datetime
    items: list[TopStoryItemOut]
