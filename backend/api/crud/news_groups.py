"""Data access for news-story grouping (NewsGroup / news_group_entries) and
the per-entry embeddings that drive it. Called from
`api.services.grouping`.
"""

import logging
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from infrastructure.models.news import (
    ClassificationStatus,
    NewsEntryModel,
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
