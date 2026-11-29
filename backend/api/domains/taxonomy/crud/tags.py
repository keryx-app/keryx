"""Queries for the `tag_categories` and `tags` tables."""

from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.domains.taxonomy.types import TagCategoryItem, TagItem, TagWithCategoryItem
from infrastructure.models.news import Tag, TagCategory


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


async def select_tags_by_titles(titles: list[str], db: AsyncSession) -> list[TagItem]:
    """Only the tags among `titles` that currently exist -- used by the
    merge-tags migration (api.services.tag_merging) to find whichever
    source/target tags of a merge group are still present on a possibly
    interrupted re-run; a title already merged away is silently absent
    rather than erroring."""
    q = select(Tag).where(Tag.title.in_(titles))
    result = await db.execute(q)
    return [TagItem.model_validate(row[0]) for row in result.fetchall()]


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
    """Deletes the tag and commits. `news_entry_tags` (owned by news) has no
    `ON DELETE` on its `tag_id` foreign key, so the caller must already have
    removed the tag's links in this same transaction -- see
    `service.tags.remove_tag`'s `unlink_tag`. The commit here covers both."""
    await db.execute(delete(Tag).where(Tag.id == tag_id))
    await db.commit()
