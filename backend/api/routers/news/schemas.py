from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from infrastructure.models.user import EntityRule, ReaderEventSource


class NewsFeedOut(BaseModel):
    id: str
    name: str

    class Config:
        from_attributes = True


class NewsEntryTagCategoryOut(BaseModel):
    id: str
    name: str

    class Config:
        from_attributes = True


class NewsEntryTagOut(BaseModel):
    id: str
    title: str
    category: NewsEntryTagCategoryOut

    class Config:
        from_attributes = True


class FeedTagsOut(BaseModel):
    tags: list[NewsEntryTagOut]


class NewsEntryEntityOut(BaseModel):
    id: str
    name: str
    rule: EntityRule | None

    class Config:
        from_attributes = True


class NewsEntryOut(BaseModel):
    id: str
    title: str
    url: str
    date: datetime
    external_id: str | None
    news_feed: NewsFeedOut
    is_paywalled: bool
    tag: NewsEntryTagOut | None
    bookmarked: bool = False
    # Read from `NewsEntryItem.entities_with_rules`; see api/crud/news.py for
    # why the internal field isn't called `entities`.
    entities: list[NewsEntryEntityOut] = Field(
        default_factory=list, validation_alias="entities_with_rules"
    )

    class Config:
        from_attributes = True


class NewsEntryFeedItemOut(NewsEntryOut):
    type: Literal["entry"] = "entry"


class NewsGroupOut(BaseModel):
    type: Literal["group"] = "group"
    id: str
    title: str
    tag: NewsEntryTagOut
    entries: list[NewsEntryOut]

    class Config:
        from_attributes = True


FeedItemOut = Annotated[
    NewsGroupOut | NewsEntryFeedItemOut, Field(discriminator="type")
]


class PaginationOut(BaseModel):
    total: int
    limit: int
    offset: int


class PaginatedNewsOut(BaseModel):
    items: list[FeedItemOut]
    pagination: PaginationOut


class BookmarkOut(BaseModel):
    news_entry_id: str

    class Config:
        from_attributes = True


class EntryOpenIn(BaseModel):
    source: ReaderEventSource
