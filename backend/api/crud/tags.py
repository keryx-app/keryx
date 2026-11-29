"""Legacy: queries over `news_entry_tags` (owned by news): retagging entries,
unlinking a tag, and the per-tag distribution for tagging health. They move to
the news domain in KER-253. Tag and tag-category queries live in
`api.domains.taxonomy.crud.tags`."""

import logging
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import and_, delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import (
    ClassificationStatus,
    NewsEntryModel,
    Tag,
    TagCategory,
    news_entry_tags,
)

logger = logging.getLogger(__name__)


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


async def delete_news_entry_tags_for_tag(tag_id: str, db: AsyncSession) -> None:
    """Drops every `news_entry_tags` row for `tag_id` without committing, so
    the taxonomy tag delete that follows commits both together (the
    `unlink_tag` callback of `api.domains.taxonomy.remove_tag`)."""
    await db.execute(delete(news_entry_tags).where(news_entry_tags.c.tag_id == tag_id))
