"""Data access for the news summary digest: topic candidate selection
(api.services.summaries.select_ranked_topic_candidates), the `summaries` /
`summary_topics` tables, and the cheap counts staleness detection needs.
"""

import logging
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import (
    NewsEntryModel,
    NewsGroup,
    Tag,
    news_entry_tags,
    news_group_entries,
)

logger = logging.getLogger(__name__)


class SummaryCandidateItem(BaseModel):
    """One candidate topic for a summary -- a `NewsGroup` or a standalone
    `NewsEntryModel` -- scoped to whatever window it was queried for.
    `entry_ids` are only the members whose `date` fell inside that window,
    not a group's full historical membership; `source_count == len(entry_ids)`.
    """

    item_key: str
    tag_id: str
    source_count: int
    most_recent_date: datetime
    entry_ids: list[str]


async def select_group_candidates(
    muted_tag_ids: list[str],
    window_start: datetime,
    window_end: datetime,
    db: AsyncSession,
) -> list[SummaryCandidateItem]:
    """NewsGroups with at least one member entry published inside the
    window. `source_count`/`entry_ids` cover only those in-window members."""
    stmt = (
        select(
            NewsGroup.id,
            NewsGroup.tag_id,
            func.count(NewsEntryModel.id),
            func.max(NewsEntryModel.date),
            func.array_agg(NewsEntryModel.id),
        )
        .select_from(NewsGroup)
        .join(news_group_entries, news_group_entries.c.news_group_id == NewsGroup.id)
        .join(NewsEntryModel, NewsEntryModel.id == news_group_entries.c.news_entry_id)
        .where(NewsEntryModel.date >= window_start, NewsEntryModel.date <= window_end)
        .group_by(NewsGroup.id, NewsGroup.tag_id)
    )
    if muted_tag_ids:
        stmt = stmt.where(NewsGroup.tag_id.notin_(muted_tag_ids))
    result = await db.execute(stmt)
    return [
        SummaryCandidateItem(
            item_key=group_id,
            tag_id=tag_id,
            source_count=count,
            most_recent_date=most_recent,
            entry_ids=list(entry_ids),
        )
        for group_id, tag_id, count, most_recent, entry_ids in result.all()
    ]


async def select_standalone_entry_candidates(
    muted_tag_ids: list[str],
    window_start: datetime,
    window_end: datetime,
    db: AsyncSession,
) -> list[SummaryCandidateItem]:
    """Tagged NewsEntryModel rows that belong to no NewsGroup, published
    inside the window."""
    stmt = (
        select(NewsEntryModel.id, Tag.id, NewsEntryModel.date)
        .select_from(NewsEntryModel)
        .join(news_entry_tags, news_entry_tags.c.news_entry_id == NewsEntryModel.id)
        .join(Tag, Tag.id == news_entry_tags.c.tag_id)
        .outerjoin(
            news_group_entries,
            news_group_entries.c.news_entry_id == NewsEntryModel.id,
        )
        .where(
            news_group_entries.c.news_entry_id.is_(None),
            NewsEntryModel.date >= window_start,
            NewsEntryModel.date <= window_end,
        )
    )
    if muted_tag_ids:
        stmt = stmt.where(Tag.id.notin_(muted_tag_ids))
    result = await db.execute(stmt)
    return [
        SummaryCandidateItem(
            item_key=entry_id,
            tag_id=tag_id,
            source_count=1,
            most_recent_date=date,
            entry_ids=[entry_id],
        )
        for entry_id, tag_id, date in result.all()
    ]
