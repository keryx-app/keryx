"""Data access for the shared story-candidate set (`story_candidates` /
`infrastructure.models.news.StoryCandidate`) and the per-entry rows
`api.services.story_candidates` builds it from.

A story is keyed like a feed item: the `NewsGroup.id` for a grouped entry,
the entry's own id for a standalone one. Only tagged entries count, the
same rule the feed applies.
"""

from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from infrastructure.models.news import (
    NewsEntryModel,
    NewsFeed,
    NewsGroup,
    NewsSource,
    StoryCandidate,
    news_entry_tags,
    news_group_entries,
)


class StoryEntryRow(BaseModel):
    entry_id: str
    item_id: str
    tag_id: str
    source_id: str
    is_paywalled: bool
    has_content: bool
    date: datetime
    embedding: list[float] | None


class StoryCandidateRow(BaseModel):
    item_id: str
    candidate_id: str
    tag_id: str
    publisher_count: int
    importance: float
    also_only: bool
    earliest_entry_at: datetime
    latest_entry_at: datetime


def _item_key():
    return func.coalesce(news_group_entries.c.news_group_id, NewsEntryModel.id)


async def select_story_entries(
    since: datetime, db: AsyncSession
) -> list[StoryEntryRow]:
    """Every tagged entry of every story that has at least one tagged entry
    dated at or after `since` -- including that story's older entries, so a
    long-running group keeps all its publishers and embeddings. A grouped
    entry's tag is its group's tag. `has_content` is true when the extracted
    text is non-blank; the text itself isn't loaded."""
    # The "which stories are active" subquery uses its own aliases: it sits
    # in the outer query's WHERE, and SQLAlchemy would otherwise
    # auto-correlate its tables to the outer ones and silently break it.
    active_entry = aliased(NewsEntryModel)
    active_tags = news_entry_tags.alias("active_tags")
    active_groups = news_group_entries.alias("active_groups")
    active_key = func.coalesce(active_groups.c.news_group_id, active_entry.id)
    active_items = (
        select(active_key)
        .select_from(active_entry)
        .join(active_tags, active_tags.c.news_entry_id == active_entry.id)
        .outerjoin(active_groups, active_groups.c.news_entry_id == active_entry.id)
        .group_by(active_key)
        .having(func.max(active_entry.date) >= since)
    )
    item_key = _item_key()
    has_content = func.length(func.btrim(func.coalesce(NewsEntryModel.content, ""))) > 0
    stmt = (
        select(
            NewsEntryModel.id,
            item_key,
            func.coalesce(NewsGroup.tag_id, news_entry_tags.c.tag_id),
            NewsSource.id,
            NewsSource.is_paywalled,
            has_content,
            NewsEntryModel.date,
            NewsEntryModel.embedding,
        )
        .select_from(NewsEntryModel)
        .join(news_entry_tags, news_entry_tags.c.news_entry_id == NewsEntryModel.id)
        .outerjoin(
            news_group_entries,
            news_group_entries.c.news_entry_id == NewsEntryModel.id,
        )
        .outerjoin(NewsGroup, NewsGroup.id == news_group_entries.c.news_group_id)
        .join(NewsFeed, NewsFeed.id == NewsEntryModel.news_feed_id)
        .join(NewsSource, NewsSource.id == NewsFeed.news_source_id)
        .where(item_key.in_(active_items))
        .order_by(NewsEntryModel.id)
    )
    result = await db.execute(stmt)
    return [
        StoryEntryRow(
            entry_id=entry_id,
            item_id=item_id,
            tag_id=tag_id,
            source_id=source_id,
            is_paywalled=is_paywalled,
            has_content=content_present,
            date=date,
            embedding=list(embedding) if embedding is not None else None,
        )
        for (
            entry_id,
            item_id,
            tag_id,
            source_id,
            is_paywalled,
            content_present,
            date,
            embedding,
        ) in result.all()
    ]


async def select_story_publisher_counts(since: datetime, db: AsyncSession) -> list[int]:
    """The number of distinct news sources per story, counting only tagged
    entries dated at or after `since`. Feeds the importance percentile in
    `api.services.story_candidates`."""
    item_key = _item_key()
    stmt = (
        select(func.count(func.distinct(NewsFeed.news_source_id)))
        .select_from(NewsEntryModel)
        .join(news_entry_tags, news_entry_tags.c.news_entry_id == NewsEntryModel.id)
        .outerjoin(
            news_group_entries,
            news_group_entries.c.news_entry_id == NewsEntryModel.id,
        )
        .join(NewsFeed, NewsFeed.id == NewsEntryModel.news_feed_id)
        .where(NewsEntryModel.date >= since)
        .group_by(item_key)
    )
    result = await db.execute(stmt)
    return [row[0] for row in result.all()]


async def replace_story_candidates(
    rows: list[StoryCandidateRow], computed_at: datetime, db: AsyncSession
) -> None:
    """Replaces the whole `story_candidates` table with `rows`, in one
    transaction -- readers see either the complete old set or the complete
    new one, never a mix."""
    await db.execute(delete(StoryCandidate))
    if rows:
        await db.execute(
            insert(StoryCandidate),
            [{**row.model_dump(), "computed_at": computed_at} for row in rows],
        )
    await db.commit()
