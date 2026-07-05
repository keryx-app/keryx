from pydantic import BaseModel

from infrastructure.models.news import FeedType


class NewsSourceOut(BaseModel):
    id: str
    name: str
    feed_url: str
    feed_type: FeedType

    class Config:
        from_attributes = True


class NewsSourceIn(BaseModel):
    name: str
    feed_url: str
    feed_type: FeedType


class NewsSourcesOut(BaseModel):
    news_sources: list[NewsSourceOut]
