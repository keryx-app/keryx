"""Plain data types returned by the newsletters domain. No ORM objects."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from api.domains.news.types import NewsEntryTagItem
from infrastructure.models.newsletter import (
    NewsletterDeliveryStatus,
    NewsletterFrequency,
    Weekday,
)
from infrastructure.models.summary import SummaryStatus


class NewsletterPreferenceItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    frequency: NewsletterFrequency
    send_hour: int
    weekday: Weekday | None
    timezone: str
    next_send_at: datetime
    created_at: datetime
    updated_at: datetime


class NewsletterDeliveryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: uuid.UUID
    scheduled_for: datetime
    summary_id: str | None
    status: NewsletterDeliveryStatus
    resend_id: str | None
    error: str | None
    created_at: datetime
    sent_at: datetime | None


class SummaryCandidateItem(BaseModel):
    """One candidate topic for a summary -- a story update -- scoped to
    whatever window it was queried for. `entry_ids` are only the articles
    whose `date` fell inside that window, not the update's full history;
    `source_count == len(entry_ids)`.
    """

    item_key: str
    tag_id: str
    source_count: int
    most_recent_date: datetime
    entry_ids: list[str]


class SummaryTopicItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    position: int
    tag: NewsEntryTagItem
    text: str
    sources_count: int


class SummarySourceItem(BaseModel):
    """One article behind a summary topic, as the newsletter links it."""

    title: str
    url: str
    source_name: str


class SummaryTopicWithSourcesItem(BaseModel):
    position: int
    tag_title: str
    text: str
    sources: list[SummarySourceItem]


class SummaryItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    status: SummaryStatus
    window_start: datetime
    window_end: datetime
    model: str | None
    error: str | None
    created_at: datetime
    completed_at: datetime | None
    topics: list[SummaryTopicItem] = []
