"""Data access for the shared story-candidate set (`story_candidates` /
`infrastructure.models.news.StoryCandidate`) and the per-entry rows
`api.services.story_candidates` builds it from.

A story is keyed like a feed item: the `NewsGroup.id` for a grouped entry,
the entry's own id for a standalone one. Only tagged entries count, the
same rule the feed applies.
"""

from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import ColumnElement, delete, exists, func, insert, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from infrastructure.models.news import (
    NewsEntryModel,
    NewsFeed,
    NewsGroup,
    NewsSource,
    StoryCandidate,
    TopStoryCandidateModel,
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


def build_active_story_filter(since: datetime) -> ColumnElement[bool]:
    """A WHERE clause matching every entry of every story that has at least
    one tagged entry dated at or after `since`, including that story's older
    entries. The outer query must select from `NewsEntryModel` outer-joined
    to `news_group_entries`."""
    # The "which stories are active" subqueries use their own aliases: they
    # sit in the outer query's WHERE, and SQLAlchemy would otherwise
    # auto-correlate its tables to the outer ones and silently break it.
    active_entry = aliased(NewsEntryModel)
    active_tags = news_entry_tags.alias("active_tags")
    active_groups = news_group_entries.alias("active_groups")
    # A story is active when it has a tagged entry dated >= since: a group
    # holding such an entry, or such an entry in no group. Matching on these
    # two id sets keeps the outer query off the full entry history.
    active_group_ids = (
        select(active_groups.c.news_group_id)
        .select_from(active_entry)
        .join(active_tags, active_tags.c.news_entry_id == active_entry.id)
        .join(active_groups, active_groups.c.news_entry_id == active_entry.id)
        .where(active_entry.date >= since)
        .distinct()
    )
    # EXISTS / NOT EXISTS, not JOIN + LEFT JOIN ... IS NULL: Postgres
    # estimated that anti-join at 1 row and picked a nested loop over every
    # tag row, which took minutes on a 30-day window.
    active_entry_ids = select(active_entry.id).where(
        active_entry.date >= since,
        exists().where(active_tags.c.news_entry_id == active_entry.id),
        ~exists().where(active_groups.c.news_entry_id == active_entry.id),
    )
    return or_(
        news_group_entries.c.news_group_id.in_(active_group_ids),
        NewsEntryModel.id.in_(active_entry_ids),
    )


async def select_story_entries(
    since: datetime, db: AsyncSession
) -> list[StoryEntryRow]:
    """Every tagged entry of every story that has at least one tagged entry
    dated at or after `since` -- including that story's older entries, so a
    long-running group keeps all its publishers and embeddings. A grouped
    entry's tag is its group's tag. `has_content` is true when the extracted
    text is non-blank; the text itself isn't loaded."""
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
        .where(build_active_story_filter(since))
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
    # Serialises overlapping ingest runs (plain reads still go through).
    await db.execute(text("LOCK TABLE story_candidates IN EXCLUSIVE MODE"))
    await db.execute(delete(StoryCandidate))
    if rows:
        await db.execute(
            insert(StoryCandidate),
            [{**row.model_dump(), "computed_at": computed_at} for row in rows],
        )
    await db.commit()


async def select_story_candidates(db: AsyncSession) -> list[StoryCandidateRow]:
    """Every row of the shared `story_candidates` table, by `item_id`."""
    result = await db.execute(select(StoryCandidate).order_by(StoryCandidate.item_id))
    return [
        StoryCandidateRow.model_validate(row, from_attributes=True)
        for row in result.scalars().all()
    ]


async def select_latest_candidates_computed_at(db: AsyncSession) -> datetime | None:
    """When the last ingest run replaced `story_candidates`, or `None` if the
    table is empty. A draft computed before this is stale."""
    result = await db.execute(select(func.max(StoryCandidate.computed_at)))
    return result.scalar_one()


async def select_merged_item_ids(
    candidate_ids: list[str], db: AsyncSession
) -> dict[str, list[str]]:
    """Each candidate's stories (itself and anything merged into it), by
    item id. A candidate that has left `story_candidates` is missing from
    the result."""
    if not candidate_ids:
        return {}
    result = await db.execute(
        select(StoryCandidate.candidate_id, StoryCandidate.item_id)
        .where(StoryCandidate.candidate_id.in_(candidate_ids))
        .order_by(StoryCandidate.item_id)
    )
    merged: dict[str, list[str]] = {}
    for candidate_id, item_id in result.all():
        merged.setdefault(candidate_id, []).append(item_id)
    return merged


async def replace_top_story_candidates(
    sets: dict[str, list[StoryCandidateRow]], computed_at: datetime, db: AsyncSession
) -> None:
    """Replaces every period's set in `top_story_candidates` with `sets`
    (rows by period), in one transaction, like `replace_story_candidates`."""
    await db.execute(text("LOCK TABLE top_story_candidates IN EXCLUSIVE MODE"))
    await db.execute(delete(TopStoryCandidateModel))
    values = [
        {**row.model_dump(), "period": period, "computed_at": computed_at}
        for period, rows in sets.items()
        for row in rows
    ]
    if values:
        await db.execute(insert(TopStoryCandidateModel), values)
    await db.commit()


async def select_top_story_candidates(
    period: str, db: AsyncSession
) -> list[StoryCandidateRow]:
    """Every row of `period`'s set in `top_story_candidates`, by `item_id`."""
    result = await db.execute(
        select(TopStoryCandidateModel)
        .where(TopStoryCandidateModel.period == period)
        .order_by(TopStoryCandidateModel.item_id)
    )
    return [
        StoryCandidateRow.model_validate(row, from_attributes=True)
        for row in result.scalars().all()
    ]


async def select_top_candidates_computed_at(db: AsyncSession) -> datetime | None:
    """When the last ingest run replaced `top_story_candidates`, or `None` if
    the table is empty."""
    result = await db.execute(select(func.max(TopStoryCandidateModel.computed_at)))
    return result.scalar_one()
