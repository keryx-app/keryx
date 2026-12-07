"""Plain data types returned by the ranking domain: candidate and score rows,
and the Top stories response shapes. No ORM objects."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

from api.domains.stories.service.view import (
    ArticleView,
    MatchedView,
    RegionChip,
    TagChip,
)


def _default_story_id(data):
    """Rows without a story id are an update standing alone: its own id
    stands in for the story."""
    if isinstance(data, dict) and not data.get("story_id"):
        return {**data, "story_id": data.get("item_id")}
    return data


class StoryEntryRow(BaseModel):
    entry_id: str
    item_id: str
    story_id: str
    tag_id: str

    _story_id = model_validator(mode="before")(_default_story_id)
    source_id: str
    is_paywalled: bool
    has_content: bool
    date: datetime


class StoryCandidateRow(BaseModel):
    """A candidate row; `item_id` is the row's story update id
    (`story_update_id` in the table) and `story_id` the story it's in."""

    item_id: str
    story_id: str
    candidate_id: str
    tag_id: str
    publisher_count: int
    importance: float
    also_only: bool
    earliest_entry_at: datetime
    latest_entry_at: datetime

    _story_id = model_validator(mode="before")(_default_story_id)


class StoryTimelineUpdateRow(BaseModel):
    id: str
    # The update's headline, or its newest article's title when it has none.
    headline: str
    first_entry_at: datetime


class StoryTimelineRow(BaseModel):
    story_id: str
    title: str | None
    tldr: str | None = None
    # Every update of the story that has articles, oldest first.
    updates: list[StoryTimelineUpdateRow]


class EntryAffinityRow(BaseModel):
    entry_id: str
    item_id: str
    affinity: float
    explicit_affinity: float
    date: datetime


class EntryMatchRow(BaseModel):
    tags: list[str] = Field(default_factory=list)
    regions: list[str] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)


class Period(StrEnum):
    DAY = "day"
    WEEK = "week"
    MONTH = "month"


class TopStoryPeriodUpdate(BaseModel):
    id: str
    headline: str
    summary: str | None
    date: datetime
    publisher_count: int


class TopStoryEarlierUpdate(BaseModel):
    id: str
    headline: str
    date: datetime


class TopStoryItem(BaseModel):
    candidate_id: str
    story_id: str
    rank: int
    title: str
    tldr: str | None = None
    headline: str | None
    summary: str | None
    first_seen_at: datetime
    last_updated_at: datetime
    tags: list[TagChip]
    regions: list[RegionChip]
    matched: MatchedView
    publishers: list[str]
    publisher_count: int
    is_paywalled: bool
    representative_entry_id: str
    articles: list[ArticleView]
    update_count: int
    period_updates: list[TopStoryPeriodUpdate]
    earlier_updates: list[TopStoryEarlierUpdate]
    # Whether the reader saved the story (KER-241), read live.
    bookmarked: bool = False
    # Whether one of its updates in the period is breaking news under 24
    # hours old, for a reader who includes it (KER-264).
    is_breaking: bool = False


class TopStories(BaseModel):
    period: Period
    window_start: datetime
    window_end: datetime
    items: list[TopStoryItem]
