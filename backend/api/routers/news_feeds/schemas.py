from pydantic import BaseModel

from infrastructure.models.news import FeedType


class NewsFeedOut(BaseModel):
    id: str
    name: str
    feed_url: str
    feed_type: FeedType

    class Config:
        from_attributes = True


class NewsFeedIn(BaseModel):
    name: str
    feed_url: str
    feed_type: FeedType
    news_source_id: str


class NewsFeedsOut(BaseModel):
    news_feeds: list[NewsFeedOut]
