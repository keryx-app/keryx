from datetime import date, datetime

from pydantic import BaseModel

from api.routers.news.schemas import NewsEntryTagOut, NewsFeedOut, PaginationOut
from infrastructure.models.news import ClassificationStatus, FeedType


class TagCategoryOut(BaseModel):
    id: str
    name: str

    class Config:
        from_attributes = True


class TagCategoryIn(BaseModel):
    name: str


class TagCategoriesOut(BaseModel):
    tag_categories: list[TagCategoryOut]


class TagOut(BaseModel):
    id: str
    title: str
    category_id: str

    class Config:
        from_attributes = True


class TagIn(BaseModel):
    title: str
    category_id: str


class TagsOut(BaseModel):
    tags: list[TagOut]


class TagDistributionEntryOut(BaseModel):
    tag_id: str
    tag_title: str
    category_id: str
    category_name: str
    count: int
    tag_percentage: float

    class Config:
        from_attributes = True


class TaggingHealthOut(BaseModel):
    start_date: date
    end_date: date
    distribution: list[TagDistributionEntryOut]
    uncategorized_count: int


class AdminNewsEntryOut(BaseModel):
    id: str
    title: str
    url: str
    date: datetime
    external_id: str | None
    news_feed: NewsFeedOut
    is_paywalled: bool
    tag: NewsEntryTagOut | None
    classification_status: ClassificationStatus

    class Config:
        from_attributes = True


class AdminNewsEntriesOut(BaseModel):
    items: list[AdminNewsEntryOut]
    pagination: PaginationOut


class NewsFeedStatsOut(BaseModel):
    total_ingested: int
    ingested_last_24h: int

    class Config:
        from_attributes = True


class AdminNewsFeedOut(BaseModel):
    id: str
    name: str
    feed_url: str
    feed_type: FeedType
    stats: NewsFeedStatsOut

    class Config:
        from_attributes = True


class AdminNewsFeedsOut(BaseModel):
    news_feeds: list[AdminNewsFeedOut]
