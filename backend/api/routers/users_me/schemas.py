from pydantic import BaseModel

from infrastructure.models.news import RegionKind
from infrastructure.models.user import RegionPreference, TagPreference


class TagPreferenceIn(BaseModel):
    tag_id: str
    preference: TagPreference


class TagPreferencesIn(BaseModel):
    preferences: list[TagPreferenceIn]


class TagCategoryOut(BaseModel):
    id: str
    name: str

    class Config:
        from_attributes = True


class TagOut(BaseModel):
    id: str
    title: str
    category: TagCategoryOut
    preference: TagPreference

    class Config:
        from_attributes = True


class TagsOut(BaseModel):
    tags: list[TagOut]


class RegionPreferenceIn(BaseModel):
    region_id: str
    preference: RegionPreference


class RegionPreferencesIn(BaseModel):
    preferences: list[RegionPreferenceIn]


class RegionOut(BaseModel):
    id: str
    name: str
    kind: RegionKind
    parent_id: str | None
    preference: RegionPreference
    explicit: bool

    class Config:
        from_attributes = True


class RegionsOut(BaseModel):
    regions: list[RegionOut]
