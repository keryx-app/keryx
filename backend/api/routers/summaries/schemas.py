from datetime import datetime

from pydantic import BaseModel

from api.routers.news.schemas import NewsEntryTagOut
from infrastructure.models.summary import SummaryStatus


class SummaryTopicOut(BaseModel):
    id: str
    position: int
    tag: NewsEntryTagOut
    text: str
    sources_count: int

    class Config:
        from_attributes = True


class SummaryOut(BaseModel):
    id: str
    status: SummaryStatus
    window_start: datetime
    window_end: datetime
    error: str | None
    created_at: datetime
    completed_at: datetime | None
    topics: list[SummaryTopicOut]
    is_stale: bool
    stale_reasons: list[str]

    class Config:
        from_attributes = True


class SummaryQuotaOut(BaseModel):
    can_generate: bool
    used: int
    limit: int
    resets_at: datetime


class LatestSummaryOut(BaseModel):
    """`summary` is null until the user generates their first one; `quota`
    is always present so the UI can show it either way."""

    summary: SummaryOut | None
    quota: SummaryQuotaOut
