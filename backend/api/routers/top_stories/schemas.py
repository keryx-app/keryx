from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from api.routers.briefings.schemas import (
    BriefingArticleOut,
    BriefingMatchedOut,
    BriefingRegionOut,
    BriefingTagOut,
)


class TopStoryItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    candidate_id: str
    rank: int
    title: str
    headline: str | None
    summary: str | None
    first_seen_at: datetime
    last_updated_at: datetime
    tags: list[BriefingTagOut]
    regions: list[BriefingRegionOut]
    matched: BriefingMatchedOut
    publishers: list[str]
    publisher_count: int
    is_paywalled: bool
    representative_entry_id: str
    articles: list[BriefingArticleOut]


class TopStoriesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    period: Literal["day", "week", "month"]
    window_start: datetime
    window_end: datetime
    items: list[TopStoryItemOut]
