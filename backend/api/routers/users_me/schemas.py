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


class TagIdsIn(BaseModel):
    tag_ids: list[str]


class TagCategoryOut(BaseModel):
    id: str
    name: str

    class Config:
        from_attributes = True


class TagOut(BaseModel):
    id: str
    title: str
    category: TagCategoryOut

    class Config:
        from_attributes = True


class TagsOut(BaseModel):
    tags: list[TagOut]
