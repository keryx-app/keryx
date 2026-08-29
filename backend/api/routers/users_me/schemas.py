from pydantic import BaseModel

from infrastructure.models.user import TagPreference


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
