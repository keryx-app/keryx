"""Plain data types returned by the taxonomy domain. No ORM objects: crud maps
rows into these, and callers (other domains, routers) build on them."""

from pydantic import BaseModel

from infrastructure.models.news import RegionKind


class TagCategoryItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    name: str


class TagItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    title: str
    category_id: str


class TagWithCategoryItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    title: str
    category: TagCategoryItem


class EntityItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    name: str


class RegionItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    name: str
    kind: RegionKind
    parent_id: str | None
