from pydantic import BaseModel


class EntitySearchResultOut(BaseModel):
    id: str
    name: str
    article_count: int

    class Config:
        from_attributes = True


class EntitySearchOut(BaseModel):
    entities: list[EntitySearchResultOut]
