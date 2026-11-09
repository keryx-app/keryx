"""Data access for the news summary digest: topic candidate selection
(api.services.summaries.select_ranked_topic_candidates), the `summaries` /
`summary_topics` tables, and the cheap counts staleness detection needs.
"""

import logging
import uuid
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.crud.news import NewsEntryTagItem
from infrastructure.models.news import (
    NewsEntryModel,
    NewsFeed,
    NewsGroup,
    Tag,
    news_entry_tags,
    news_group_entries,
)
from infrastructure.models.summary import (
    Summary,
    SummaryKind,
    SummaryStatus,
    SummaryTopic,
    summary_topic_entries,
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


class SummaryTopicItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    position: int
    tag: NewsEntryTagItem
    text: str
    sources_count: int


class SummarySourceItem(BaseModel):
    """One article behind a summary topic, as the newsletter links it."""

    title: str
    url: str
    source_name: str


class SummaryTopicWithSourcesItem(BaseModel):
    position: int
    tag_title: str
    text: str
    sources: list[SummarySourceItem]


class SummaryItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    status: SummaryStatus
    window_start: datetime
    window_end: datetime
    model: str | None
    error: str | None
    created_at: datetime
    completed_at: datetime | None
    topics: list[SummaryTopicItem] = []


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


def _to_summary_item(summary: Summary, topics: list[SummaryTopicItem]) -> SummaryItem:
    return SummaryItem(
        id=summary.id,
        status=summary.status,
        window_start=summary.window_start,
        window_end=summary.window_end,
        model=summary.model,
        error=summary.error,
        created_at=summary.created_at,
        completed_at=summary.completed_at,
        topics=topics,
    )


async def insert_summary(
    user_id: uuid.UUID,
    window_start: datetime,
    window_end: datetime,
    db: AsyncSession,
    kind: SummaryKind = SummaryKind.ON_DEMAND,
) -> SummaryItem:
    stmt = (
        insert(Summary)
        .values(
            user_id=user_id,
            window_start=window_start,
            window_end=window_end,
            kind=kind,
        )
        .returning(Summary)
    )
    result = await db.execute(stmt)
    await db.commit()
    return _to_summary_item(result.fetchone()[0], topics=[])


async def select_pending_summary(
    user_id: uuid.UUID, db: AsyncSession
) -> SummaryItem | None:
    """The user's in-flight on-demand summary, if any. Newsletter summaries
    are ignored so a scheduled send never blocks "Generate".

    A summary can never have topics while PENDING (they're only inserted
    once generation completes), so this skips eager-loading `topics`
    entirely rather than joining tables that are guaranteed empty."""
    stmt = (
        select(Summary)
        .where(
            Summary.user_id == user_id,
            Summary.kind == SummaryKind.ON_DEMAND,
            Summary.status == SummaryStatus.PENDING,
        )
        .order_by(Summary.created_at.desc())
        .limit(1)
    )
    result = await db.execute(stmt)
    row = result.scalars().first()
    return _to_summary_item(row, topics=[]) if row is not None else None


async def select_latest_summary(
    user_id: uuid.UUID, db: AsyncSession
) -> SummaryItem | None:
    """The user's most recent on-demand summary -- the one their summary
    card shows. Newsletter summaries are never returned."""
    stmt = (
        select(Summary)
        .options(
            selectinload(Summary.topics)
            .selectinload(SummaryTopic.tag)
            .selectinload(Tag.category),
            selectinload(Summary.topics).selectinload(SummaryTopic.entries),
        )
        .where(Summary.user_id == user_id, Summary.kind == SummaryKind.ON_DEMAND)
        .order_by(Summary.created_at.desc())
        .limit(1)
    )
    result = await db.execute(stmt)
    row = result.scalars().first()
    if row is None:
        return None
    topics = [
        SummaryTopicItem(
            id=topic.id,
            position=topic.position,
            tag=NewsEntryTagItem.model_validate(topic.tag),
            text=topic.text,
            sources_count=len(topic.entries),
        )
        for topic in row.topics
    ]
    return _to_summary_item(row, topics=topics)


async def count_new_candidate_groups(
    muted_tag_ids: list[str], since: datetime, db: AsyncSession
) -> int:
    """Number of distinct NewsGroups with at least one member entry
    published strictly after `since` -- used by staleness detection's
    NEW_CONTENT check (api.services.summaries)."""
    stmt = (
        select(func.count(func.distinct(NewsGroup.id)))
        .select_from(NewsGroup)
        .join(news_group_entries, news_group_entries.c.news_group_id == NewsGroup.id)
        .join(NewsEntryModel, NewsEntryModel.id == news_group_entries.c.news_entry_id)
        .where(NewsEntryModel.date > since)
    )
    if muted_tag_ids:
        stmt = stmt.where(NewsGroup.tag_id.notin_(muted_tag_ids))
    result = await db.execute(stmt)
    return result.scalar_one()


async def count_new_candidate_standalone_entries(
    muted_tag_ids: list[str], since: datetime, db: AsyncSession
) -> int:
    """Number of tagged, ungrouped NewsEntryModel rows published strictly
    after `since` -- used by staleness detection's NEW_CONTENT check."""
    stmt = (
        select(func.count(func.distinct(NewsEntryModel.id)))
        .select_from(NewsEntryModel)
        .join(news_entry_tags, news_entry_tags.c.news_entry_id == NewsEntryModel.id)
        .outerjoin(
            news_group_entries,
            news_group_entries.c.news_entry_id == NewsEntryModel.id,
        )
        .where(
            news_group_entries.c.news_entry_id.is_(None),
            NewsEntryModel.date > since,
        )
    )
    if muted_tag_ids:
        stmt = stmt.where(news_entry_tags.c.tag_id.notin_(muted_tag_ids))
    result = await db.execute(stmt)
    return result.scalar_one()


async def insert_summary_topics(
    summary_id: str, topics: list[dict], db: AsyncSession
) -> None:
    """Persists each topic's paragraph and links its backing articles.
    `topics` items: {"position": int, "tag_id": str, "text": str,
    "entry_ids": list[str]}."""
    for topic in topics:
        stmt = (
            insert(SummaryTopic)
            .values(
                summary_id=summary_id,
                position=topic["position"],
                tag_id=topic["tag_id"],
                text=topic["text"],
            )
            .returning(SummaryTopic.id)
        )
        result = await db.execute(stmt)
        topic_id = result.scalar_one()
        if topic["entry_ids"]:
            await db.execute(
                insert(summary_topic_entries),
                [
                    {"summary_topic_id": topic_id, "news_entry_id": entry_id}
                    for entry_id in topic["entry_ids"]
                ],
            )
    await db.commit()


async def set_summary_completed(summary_id: str, model: str, db: AsyncSession) -> None:
    await db.execute(
        update(Summary)
        .where(Summary.id == summary_id)
        .values(status=SummaryStatus.COMPLETED, model=model, completed_at=func.now())
    )
    await db.commit()


async def set_summary_failed(summary_id: str, error: str, db: AsyncSession) -> None:
    await db.execute(
        update(Summary)
        .where(Summary.id == summary_id)
        .values(status=SummaryStatus.FAILED, error=error)
    )
    await db.commit()


async def select_summary_status(
    summary_id: str, db: AsyncSession
) -> SummaryStatus | None:
    stmt = select(Summary.status).where(Summary.id == summary_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def select_summary_window(
    summary_id: str, db: AsyncSession
) -> tuple[datetime, datetime] | None:
    stmt = select(Summary.window_start, Summary.window_end).where(
        Summary.id == summary_id
    )
    result = await db.execute(stmt)
    row = result.one_or_none()
    return (row.window_start, row.window_end) if row else None


async def reassign_summary_topic_tag(
    source_tag_id: str, target_tag_id: str, db: AsyncSession
) -> None:
    """Repoints every `SummaryTopic` row from `source_tag_id` to
    `target_tag_id`. Like `NewsGroup.tag_id`, `SummaryTopic.tag_id` isn't
    part of any composite key, so a plain UPDATE can't collide."""
    await db.execute(
        update(SummaryTopic)
        .where(SummaryTopic.tag_id == source_tag_id)
        .values(tag_id=target_tag_id)
    )
    await db.commit()


async def delete_summary_topics_by_tag_id(tag_id: str, db: AsyncSession) -> int:
    """Deletes every `SummaryTopic` row for `tag_id`. Its
    `summary_topic_entries` rows cascade automatically (`ondelete="cascade"`
    on that FK), unlike `NewsGroup`'s `news_group_entries`, so no explicit
    child cleanup is needed here. Used when a tag is being removed entirely
    rather than merged (KER-145's US Sports removal) -- these historical
    digest paragraphs have no surviving tag to reassign to. Returns the
    number of rows deleted.
    """
    ids_stmt = select(SummaryTopic.id).where(SummaryTopic.tag_id == tag_id)
    result = await db.execute(ids_stmt)
    topic_ids = [row[0] for row in result.all()]
    if not topic_ids:
        return 0
    await db.execute(delete(SummaryTopic).where(SummaryTopic.id.in_(topic_ids)))
    await db.commit()
    return len(topic_ids)


async def count_summaries_since(
    user_id: uuid.UUID, since: datetime, db: AsyncSession
) -> int:
    """Pending and completed on-demand summaries the user created at or
    after `since`. Failed attempts and newsletter summaries are excluded --
    newsletters don't count toward the plan quota."""
    stmt = (
        select(func.count())
        .select_from(Summary)
        .where(
            Summary.user_id == user_id,
            Summary.kind == SummaryKind.ON_DEMAND,
            Summary.status.in_([SummaryStatus.PENDING, SummaryStatus.COMPLETED]),
            Summary.created_at >= since,
        )
    )
    result = await db.execute(stmt)
    return result.scalar_one()


async def lock_summary_generation(user_id: uuid.UUID, db: AsyncSession) -> None:
    """Serializes summary generation per user: blocks until no other
    transaction holds this user's lock. Transaction-scoped, so it is
    released by the next commit or rollback on `db`."""
    await db.execute(
        select(func.pg_advisory_xact_lock(func.hashtext(f"summary:{user_id}")))
    )


async def select_summary_topics_with_sources(
    summary_id: str, db: AsyncSession
) -> list[SummaryTopicWithSourcesItem]:
    """A summary's topics in order, each with its articles (newest first)
    and their publisher names -- what the newsletter email shows."""
    stmt = (
        select(SummaryTopic)
        .options(
            selectinload(SummaryTopic.tag),
            selectinload(SummaryTopic.entries)
            .selectinload(NewsEntryModel.news_feed)
            .selectinload(NewsFeed.news_source),
        )
        .where(SummaryTopic.summary_id == summary_id)
        .order_by(SummaryTopic.position)
    )
    topics = (await db.execute(stmt)).scalars().all()
    return [
        SummaryTopicWithSourcesItem(
            position=topic.position,
            tag_title=topic.tag.title,
            text=topic.text,
            sources=[
                SummarySourceItem(
                    title=entry.title,
                    url=entry.url,
                    source_name=entry.news_feed.news_source.name,
                )
                for entry in sorted(
                    topic.entries, key=lambda entry: entry.date, reverse=True
                )
            ],
        )
        for topic in topics
    ]
