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
