from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from infrastructure.models.user import ReaderEventSource, VoteType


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


class NewsEntryOut(BaseModel):
    id: str
    title: str
    url: str
    date: datetime
    external_id: str | None
    news_feed: NewsFeedOut
    is_paywalled: bool
    tag: NewsEntryTagOut | None
    vote: VoteType | None = None
    bookmarked: bool = False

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


class VoteIn(BaseModel):
    vote_type: VoteType


class VoteOut(BaseModel):
    news_entry_id: str
    vote_type: VoteType

    class Config:
        from_attributes = True


class BookmarkOut(BaseModel):
    news_entry_id: str

    class Config:
        from_attributes = True


class EntryOpenIn(BaseModel):
    source: ReaderEventSource
