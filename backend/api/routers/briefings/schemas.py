from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class BriefingTagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str


class BriefingRegionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str


class BriefingMatchedOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    tags: list[str]
    regions: list[str]
    entities: list[str]


class BriefingArticleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str = Field(validation_alias="entry_id")
    title: str
    url: str
    date: datetime
    publisher: str
    is_paywalled: bool


class BriefingItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    candidate_id: str
    tier: Literal["lead", "topics", "world", "also"]
    position: int
    headline: str
    summary: str | None
    summary_pending: bool
    tags: list[BriefingTagOut]
    regions: list[BriefingRegionOut]
    is_new: bool
    why: str | None
    matched: BriefingMatchedOut
    publishers: list[str]
    publisher_count: int
    articles: list[BriefingArticleOut]
    new_article_count: int | None
    is_paywalled: bool
    bookmarked: bool
    representative_entry_id: str


class BriefingOut(BaseModel):
    id: str
    window_start: datetime
    window_end: datetime
    opened_at: datetime | None
    new_count: int
    remaining_count: int
    items: list[BriefingItemOut]


class BriefingOpenedOut(BaseModel):
    id: str
    opened_at: datetime
