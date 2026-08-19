from datetime import date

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


class TagDistributionEntryOut(BaseModel):
    tag_id: str
    tag_title: str
    category_id: str
    category_name: str
    count: int

    class Config:
        from_attributes = True


class TaggingHealthOut(BaseModel):
    start_date: date
    end_date: date
    distribution: list[TagDistributionEntryOut]
    uncategorized_count: int
