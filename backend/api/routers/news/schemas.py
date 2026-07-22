from datetime import datetime

from pydantic import BaseModel


class NewsEntryOut(BaseModel):
    id: str
    title: str
    url: str
    date: datetime
    external_id: str | None
    news_source_id: str

    class Config:
        from_attributes = True


class PaginationOut(BaseModel):
    total: int
    limit: int
    offset: int


class PaginatedNewsOut(BaseModel):
    items: list[NewsEntryOut]
    pagination: PaginationOut
