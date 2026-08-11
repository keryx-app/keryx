from pydantic import BaseModel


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
