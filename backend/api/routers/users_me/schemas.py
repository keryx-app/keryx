from pydantic import BaseModel

from infrastructure.models.news import FeedType


class NewsSourceIdsIn(BaseModel):
    news_source_ids: list[str]


class NewsSourceOut(BaseModel):
    id: str
    name: str
    feed_url: str
    feed_type: FeedType

    class Config:
        from_attributes = True


class NewsSourcesOut(BaseModel):
    news_sources: list[NewsSourceOut]
