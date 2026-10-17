"""Data access for news-story grouping (NewsGroup / news_group_entries) and
the per-entry embeddings that drive it. Called from
`api.services.grouping`.
"""

import logging
import uuid
from collections import defaultdict
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import delete, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.crud.news import NewsEntryItem, NewsEntryTagItem
from api.crud.news_scoring import build_news_score_expression
from infrastructure.models.news import (
    ClassificationStatus,
    NewsEntryModel,
    NewsFeed,
    NewsGroup,
    Tag,
    news_entry_tags,
    news_group_entries,
)

logger = logging.getLogger(__name__)


class NewsEntryGroupingInfo(BaseModel):
    id: str
    title: str
    content: str | None
    ingested_at: datetime
    classification_status: ClassificationStatus
    tag_id: str | None


async def select_news_entry_grouping_info(
    entry_id: str, db: AsyncSession
) -> NewsEntryGroupingInfo | None:
    """The subset of an entry's state `api.services.grouping` needs: whether
    it's CLASSIFIED, its tag (grouping's candidate-scoping key), and the
    text used to build its embedding."""
    stmt = (
        select(NewsEntryModel)
        .options(selectinload(NewsEntryModel.tags))
        .where(NewsEntryModel.id == entry_id)
    )
    result = await db.execute(stmt)
    row = result.fetchone()
    if row is None:
        return None
    entry = row[0]
    return NewsEntryGroupingInfo(
        id=entry.id,
        title=entry.title,
        content=entry.content,
        ingested_at=entry.ingested_at,
        classification_status=entry.classification_status,
        tag_id=entry.tag.id if entry.tag else None,
    )


async def set_news_entry_embedding(
    entry_id: str, embedding: list[float], db: AsyncSession
) -> None:
    """Sets `embedding` for a single entry. Called once per entry by
    `api.services.grouping.group_news_entry`, mirroring
    `api.crud.news.set_news_entry_content`'s one-entry-per-commit shape."""
    await db.execute(
        update(NewsEntryModel)
        .where(NewsEntryModel.id == entry_id)
        .values(embedding=embedding)
    )
    await db.commit()


class EmbeddingCandidateItem(BaseModel):
    id: str
    title: str
    embedding: list[float]
    group_id: str | None


async def select_embedding_candidates(
    tag_id: str, exclude_entry_id: str, since: datetime, db: AsyncSession
) -> list[EmbeddingCandidateItem]:
    """Every other CLASSIFIED entry sharing `tag_id`, ingested at or after
    `since`, with an embedding already computed -- the candidate pool for
    `api.services.grouping`'s join/merge decision. `group_id` is `None` for
    a candidate that isn't in any group yet."""
    stmt = (
        select(
            NewsEntryModel.id,
            NewsEntryModel.title,
            NewsEntryModel.embedding,
            news_group_entries.c.news_group_id,
        )
        .join(news_entry_tags, news_entry_tags.c.news_entry_id == NewsEntryModel.id)
        .outerjoin(
            news_group_entries,
            news_group_entries.c.news_entry_id == NewsEntryModel.id,
        )
        .where(
            news_entry_tags.c.tag_id == tag_id,
            NewsEntryModel.id != exclude_entry_id,
            NewsEntryModel.ingested_at >= since,
            NewsEntryModel.embedding.is_not(None),
        )
    )
    result = await db.execute(stmt)
    return [
        EmbeddingCandidateItem(
            id=entry_id, title=title, embedding=embedding, group_id=group_id
        )
        for entry_id, title, embedding, group_id in result.all()
    ]


async def create_news_group(
    title: str, tag_id: str, entry_ids: list[str], db: AsyncSession
) -> str:
    """Creates a new group with the given title and tag, and adds
    `entry_ids` as its initial members. Returns the new group's id."""
    stmt = insert(NewsGroup).values(title=title, tag_id=tag_id).returning(NewsGroup.id)
    result = await db.execute(stmt)
    await db.commit()
    group_id = result.scalar_one()
    await add_entries_to_group(group_id, entry_ids, db)
    return group_id


async def add_entries_to_group(
    group_id: str, entry_ids: list[str], db: AsyncSession
) -> None:
    """Adds each of `entry_ids` to `group_id`. Rows that already exist are
    left untouched (ON CONFLICT DO NOTHING) so an Inngest step retry
    re-running grouping for the same entry converges rather than raising on
    the composite primary key."""
    if not entry_ids:
        return
    await db.execute(
        pg_insert(news_group_entries)
        .values(
            [
                {"news_group_id": group_id, "news_entry_id": entry_id}
                for entry_id in entry_ids
            ]
        )
        .on_conflict_do_nothing()
    )
    await db.commit()


async def merge_news_groups(
    surviving_group_id: str, absorbed_group_ids: list[str], db: AsyncSession
) -> None:
    """Reassigns every member of each group in `absorbed_group_ids` to
    `surviving_group_id`, then deletes the now-empty absorbed group rows."""
    if not absorbed_group_ids:
        return
    await db.execute(
        update(news_group_entries)
        .where(news_group_entries.c.news_group_id.in_(absorbed_group_ids))
        .values(news_group_id=surviving_group_id)
    )
    await db.execute(delete(NewsGroup).where(NewsGroup.id.in_(absorbed_group_ids)))
    await db.commit()


async def reassign_news_group_tag(
    source_tag_id: str, target_tag_id: str, db: AsyncSession
) -> None:
    """Repoints every `NewsGroup` row from `source_tag_id` to
    `target_tag_id`. Unlike `news_entry_tags`, `tag_id` isn't part of any
    composite key on `news_groups`, so a plain UPDATE can't collide."""
    await db.execute(
        update(NewsGroup)
        .where(NewsGroup.tag_id == source_tag_id)
        .values(tag_id=target_tag_id)
    )
    await db.commit()


async def delete_news_groups_by_tag_id(tag_id: str, db: AsyncSession) -> int:
    """Deletes every `NewsGroup` row tagged `tag_id`, along with their
    `news_group_entries` membership rows (no cascade on that FK, so the
    membership rows must go first). Used when a tag is being removed
    entirely rather than merged (KER-145's US Sports removal) -- those
    groups have no surviving tag to reassign to; their member entries are
    left in place, just no longer grouped. Returns the number of groups
    deleted.
    """
    group_ids_stmt = select(NewsGroup.id).where(NewsGroup.tag_id == tag_id)
    result = await db.execute(group_ids_stmt)
    group_ids = [row[0] for row in result.all()]
    if not group_ids:
        return 0
    await db.execute(
        delete(news_group_entries).where(
            news_group_entries.c.news_group_id.in_(group_ids)
        )
    )
    await db.execute(delete(NewsGroup).where(NewsGroup.id.in_(group_ids)))
    await db.commit()
    return len(group_ids)


async def update_news_group_title(group_id: str, title: str, db: AsyncSession) -> None:
    await db.execute(
        update(NewsGroup).where(NewsGroup.id == group_id).values(title=title)
    )
    await db.commit()


async def select_news_group_id_by_title(title: str, db: AsyncSession) -> str | None:
    stmt = select(NewsGroup.id).where(NewsGroup.title == title)
    result = await db.execute(stmt)
    row = result.fetchone()
    return row[0] if row else None


async def select_news_group_member_titles(group_id: str, db: AsyncSession) -> list[str]:
    stmt = (
        select(NewsEntryModel.title)
        .join(
            news_group_entries,
            news_group_entries.c.news_entry_id == NewsEntryModel.id,
        )
        .where(news_group_entries.c.news_group_id == group_id)
    )
    result = await db.execute(stmt)
    return [title for (title,) in result.all()]


async def select_oldest_group_id(group_ids: list[str], db: AsyncSession) -> str:
    stmt = (
        select(NewsGroup.id)
        .where(NewsGroup.id.in_(group_ids))
        .order_by(NewsGroup.created_at.asc())
        .limit(1)
    )
    result = await db.execute(stmt)
    return result.scalar_one()


class NewsGroupItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    title: str
    tag: NewsEntryTagItem
    entries: list[NewsEntryItem]


async def select_news_groups_by_ids(
    group_ids: list[str], user_id: uuid.UUID, db: AsyncSession
) -> list[NewsGroupItem]:
    """Full group data for `/news`: title, tag+category, and every member
    entry ordered by that member's own personalized score, descending.
    `group_ids` may include ids that aren't real groups (the feed-item
    query in `api.crud.news` doesn't know which item keys are groups vs
    standalone entries) -- those are silently skipped."""
    if not group_ids:
        return []

    groups_stmt = (
        select(NewsGroup)
        .options(selectinload(NewsGroup.tag).selectinload(Tag.category))
        .where(NewsGroup.id.in_(group_ids))
    )
    groups_result = await db.execute(groups_stmt)
    groups_by_id = {group.id: group for group in groups_result.scalars().all()}
    if not groups_by_id:
        return []

    score = build_news_score_expression(user_id)
    members_stmt = (
        select(NewsEntryModel, news_group_entries.c.news_group_id)
        .join(
            news_group_entries,
            news_group_entries.c.news_entry_id == NewsEntryModel.id,
        )
        .options(
            selectinload(NewsEntryModel.news_feed).selectinload(NewsFeed.news_source),
            selectinload(NewsEntryModel.tags).selectinload(Tag.category),
        )
        .where(news_group_entries.c.news_group_id.in_(groups_by_id.keys()))
        .order_by(news_group_entries.c.news_group_id, score.desc())
    )
    members_result = await db.execute(members_stmt)
    members_by_group: dict[str, list[NewsEntryItem]] = defaultdict(list)
    for entry, group_id in members_result.all():
        members_by_group[group_id].append(NewsEntryItem.model_validate(entry))

    return [
        NewsGroupItem(
            id=group_id,
            title=group.title,
            tag=NewsEntryTagItem.model_validate(group.tag),
            entries=members_by_group.get(group_id, []),
        )
        for group_id, group in groups_by_id.items()
    ]
