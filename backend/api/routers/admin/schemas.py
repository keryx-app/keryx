from datetime import date, datetime

from pydantic import BaseModel

from api.routers.news.schemas import NewsEntryTagOut, NewsSourceOut, PaginationOut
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
    category_percentage: float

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
    news_source: NewsSourceOut
    tag: NewsEntryTagOut | None
    classification_status: ClassificationStatus

    class Config:
        from_attributes = True


class AdminNewsEntriesOut(BaseModel):
    items: list[AdminNewsEntryOut]
    pagination: PaginationOut


class NewsSourceStatsOut(BaseModel):
    total_ingested: int
    ingested_last_24h: int

    class Config:
        from_attributes = True


class AdminNewsSourceOut(BaseModel):
    id: str
    name: str
    feed_url: str
    feed_type: FeedType
    stats: NewsSourceStatsOut

    class Config:
        from_attributes = True


class AdminNewsSourcesOut(BaseModel):
    news_sources: list[AdminNewsSourceOut]
