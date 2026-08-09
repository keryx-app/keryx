from datetime import datetime

from pydantic import BaseModel


class NewsSourceOut(BaseModel):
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


class NewsEntryOut(BaseModel):
    id: str
    title: str
    url: str
    date: datetime
    external_id: str | None
    news_source: NewsSourceOut
    tag: NewsEntryTagOut | None

    class Config:
        from_attributes = True


class PaginationOut(BaseModel):
    total: int
    limit: int
    offset: int


class PaginatedNewsOut(BaseModel):
    items: list[NewsEntryOut]
    pagination: PaginationOut
