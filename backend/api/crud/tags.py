import logging

from pydantic import BaseModel
from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from infrastructure.models.news import Tag, TagCategory, news_entry_tags

logger = logging.getLogger(__name__)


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


async def insert_tag_category(name: str, db: AsyncSession) -> TagCategoryItem:
    stmt = insert(TagCategory).values(name=name).returning(TagCategory)
    result = await db.execute(stmt)
    await db.commit()
    created = result.fetchone()[0]
    return TagCategoryItem.model_validate(created)


async def select_tag_categories(db: AsyncSession) -> list[TagCategoryItem]:
    q = select(TagCategory)
    result = await db.execute(q)
    return [TagCategoryItem.model_validate(row[0]) for row in result.fetchall()]


async def select_tag_category_by_id(
    tag_category_id: str, db: AsyncSession
) -> TagCategoryItem | None:
    q = select(TagCategory).where(TagCategory.id == tag_category_id)
    result = await db.execute(q)
    row = result.fetchone()
    return TagCategoryItem.model_validate(row[0]) if row else None


async def select_tag_category_by_name(
    name: str, db: AsyncSession
) -> TagCategoryItem | None:
    q = select(TagCategory).where(TagCategory.name == name)
    result = await db.execute(q)
    row = result.fetchone()
    return TagCategoryItem.model_validate(row[0]) if row else None


async def update_tag_category(
    tag_category_id: str, name: str, db: AsyncSession
) -> TagCategoryItem:
    stmt = (
        update(TagCategory)
        .where(TagCategory.id == tag_category_id)
        .values(name=name)
        .returning(TagCategory)
    )
    result = await db.execute(stmt)
    await db.commit()
    updated = result.fetchone()[0]
    return TagCategoryItem.model_validate(updated)


async def delete_tag_category(tag_category_id: str, db: AsyncSession) -> None:
    await db.execute(delete(TagCategory).where(TagCategory.id == tag_category_id))
    await db.commit()


async def select_tags_by_category_id(
    tag_category_id: str, db: AsyncSession
) -> list[TagItem]:
    q = select(Tag).where(Tag.category_id == tag_category_id)
    result = await db.execute(q)
    return [TagItem.model_validate(row[0]) for row in result.fetchall()]


async def insert_tag(title: str, category_id: str, db: AsyncSession) -> TagItem:
    stmt = insert(Tag).values(title=title, category_id=category_id).returning(Tag)
    result = await db.execute(stmt)
    await db.commit()
    created = result.fetchone()[0]
    return TagItem.model_validate(created)


async def select_tags(db: AsyncSession) -> list[TagItem]:
    q = select(Tag)
    result = await db.execute(q)
    return [TagItem.model_validate(row[0]) for row in result.fetchall()]


async def select_tags_with_category(db: AsyncSession) -> list[TagWithCategoryItem]:
    q = select(Tag).options(selectinload(Tag.category))
    result = await db.execute(q)
    return [TagWithCategoryItem.model_validate(row[0]) for row in result.fetchall()]


async def select_tag_by_id(tag_id: str, db: AsyncSession) -> TagItem | None:
    q = select(Tag).where(Tag.id == tag_id)
    result = await db.execute(q)
    row = result.fetchone()
    return TagItem.model_validate(row[0]) if row else None


async def select_tag_by_title(title: str, db: AsyncSession) -> TagItem | None:
    q = select(Tag).where(Tag.title == title)
    result = await db.execute(q)
    row = result.fetchone()
    return TagItem.model_validate(row[0]) if row else None


async def update_tag(
    tag_id: str, title: str, category_id: str, db: AsyncSession
) -> TagItem:
    stmt = (
        update(Tag)
        .where(Tag.id == tag_id)
        .values(title=title, category_id=category_id)
        .returning(Tag)
    )
    result = await db.execute(stmt)
    await db.commit()
    updated = result.fetchone()[0]
    return TagItem.model_validate(updated)


async def delete_tag(tag_id: str, db: AsyncSession) -> None:
    """Deletes the tag and, first, every `news_entry_tags` row pointing at
    it -- the association table's `tag_id` foreign key has no `ON DELETE`
    clause, so leaving that row in place would make the tag delete fail
    with a foreign key violation whenever the tag is still applied to a
    news entry."""
    await db.execute(delete(news_entry_tags).where(news_entry_tags.c.tag_id == tag_id))
    await db.execute(delete(Tag).where(Tag.id == tag_id))
    await db.commit()


async def set_news_entry_tag(news_entry_id: str, tag_id: str, db: AsyncSession) -> None:
    """Replaces whatever tag `news_entry_id` currently has with `tag_id`.

    Delete-then-insert in one transaction so a retried caller (e.g. Inngest's
    automatic step retries) converges on the same single-tag end state
    instead of accumulating duplicate `news_entry_tags` rows.
    """
    await db.execute(
        delete(news_entry_tags).where(news_entry_tags.c.news_entry_id == news_entry_id)
    )
    await db.execute(
        insert(news_entry_tags).values(news_entry_id=news_entry_id, tag_id=tag_id)
    )
    await db.commit()
