from pydantic import BaseModel


class TagCategoryOut(BaseModel):
    id: str
    name: str

    class Config:
        from_attributes = True


class TagCategoryIn(BaseModel):
    name: str


class TagCategoriesOut(BaseModel):
    tag_categories: list[TagCategoryOut]


class TagOut(BaseModel):
    id: str
    title: str
    category_id: str

    class Config:
        from_attributes = True


class TagIn(BaseModel):
    title: str
    category_id: str


class TagsOut(BaseModel):
    tags: list[TagOut]
