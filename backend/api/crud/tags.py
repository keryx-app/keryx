import logging
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import and_, delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from infrastructure.models.news import (
    ClassificationStatus,
    NewsEntryModel,
    Tag,
    TagCategory,
    news_entry_tags,
)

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


async def select_tags_by_titles(titles: list[str], db: AsyncSession) -> list[TagItem]:
    """Only the tags among `titles` that currently exist -- used by the
    merge-tags migration (api.services.tag_merging) to find whichever
    source/target tags of a merge group are still present on a possibly
    interrupted re-run; a title already merged away is silently absent
    rather than erroring."""
    q = select(Tag).where(Tag.title.in_(titles))
    result = await db.execute(q)
    return [TagItem.model_validate(row[0]) for row in result.fetchall()]


async def reassign_news_entry_tags(
    source_tag_id: str, target_tag_id: str, db: AsyncSession
) -> None:
    """Repoints every `news_entry_tags` row from `source_tag_id` to
    `target_tag_id`. `(news_entry_id, tag_id)` is a composite primary key,
    so an entry that already carries both tags would collide on a plain
    UPDATE -- insert the target row first (ON CONFLICT DO NOTHING covers
    that case), then drop every remaining source row, including the ones
    just made redundant.
    """
    rows_stmt = select(news_entry_tags.c.news_entry_id).where(
        news_entry_tags.c.tag_id == source_tag_id
    )
    result = await db.execute(rows_stmt)
    entry_ids = [row[0] for row in result.all()]
    if not entry_ids:
        return
    await db.execute(
        pg_insert(news_entry_tags)
        .values(
            [
                {"news_entry_id": entry_id, "tag_id": target_tag_id}
                for entry_id in entry_ids
            ]
        )
        .on_conflict_do_nothing()
    )
    await db.execute(
        delete(news_entry_tags).where(news_entry_tags.c.tag_id == source_tag_id)
    )
    await db.commit()


async def untag_and_mark_uncategorized(tag_id: str, db: AsyncSession) -> int:
    """For every entry currently tagged `tag_id`, drops that
    `news_entry_tags` row and sets `classification_status` to
    `UNCATEGORIZED` -- used when a tag is being removed entirely rather
    than merged (KER-145's US Sports removal). Leaves `classification_model`
    untouched: this is a data migration, not a reclassification. Returns
    the number of entries affected.
    """
    rows_stmt = select(news_entry_tags.c.news_entry_id).where(
        news_entry_tags.c.tag_id == tag_id
    )
    result = await db.execute(rows_stmt)
    entry_ids = [row[0] for row in result.all()]
    if not entry_ids:
        return 0
    await db.execute(delete(news_entry_tags).where(news_entry_tags.c.tag_id == tag_id))
    await db.execute(
        update(NewsEntryModel)
        .where(NewsEntryModel.id.in_(entry_ids))
        .values(classification_status=ClassificationStatus.UNCATEGORIZED)
    )
    await db.commit()
    return len(entry_ids)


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


class TagDistributionItem(BaseModel):
    tag_id: str
    tag_title: str
    category_id: str
    category_name: str
    count: int
    tag_percentage: float = 0.0


async def select_tag_distribution(
    range_start: datetime,
    range_end: datetime,
    db: AsyncSession,
    sort_by: str | None = None,
    sort_dir: str = "asc",
) -> list[TagDistributionItem]:
    """Per-tag count of news entries dated within [range_start, range_end].

    The date filter lives in the outer join's ON clause, not a WHERE clause
    -- a WHERE would silently drop tags with zero matching entries in the
    range (an inner-join-like effect), which defeats the point of a
    "distribution" view that's meant to show every tag, including quiet
    ones.
    """
    count_column = func.count(NewsEntryModel.id)
    stmt = (
        select(
            Tag.id,
            Tag.title,
            TagCategory.id,
            TagCategory.name,
            count_column,
        )
        .join(TagCategory, Tag.category_id == TagCategory.id)
        .outerjoin(news_entry_tags, news_entry_tags.c.tag_id == Tag.id)
        .outerjoin(
            NewsEntryModel,
            and_(
                NewsEntryModel.id == news_entry_tags.c.news_entry_id,
                NewsEntryModel.date >= range_start,
                NewsEntryModel.date <= range_end,
            ),
        )
        .group_by(Tag.id, Tag.title, TagCategory.id, TagCategory.name)
    )
    if sort_by == "count":
        stmt = stmt.order_by(
            count_column.asc() if sort_dir == "asc" else count_column.desc()
        )
    else:
        stmt = stmt.order_by(TagCategory.name, Tag.title)
    result = await db.execute(stmt)
    return [
        TagDistributionItem(
            tag_id=tag_id,
            tag_title=tag_title,
            category_id=category_id,
            category_name=category_name,
            count=count,
        )
        for tag_id, tag_title, category_id, category_name, count in result.all()
    ]
