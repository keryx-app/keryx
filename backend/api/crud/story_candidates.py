"""Data access for the shared story-candidate set (`story_candidates` /
`infrastructure.models.news.StoryCandidate`) and the per-entry rows
`api.services.story_candidates` builds it from.

A story is keyed by its story update (`news_entries.story_update_id`, KER-219),
whose id equals the feed item key: the group's id for a grouped entry, the
entry's own id for a standalone one. Only entries with an update count, which
are exactly the tagged ones.
"""

from datetime import datetime

from pydantic import BaseModel, model_validator
from sqlalchemy import ColumnElement, delete, func, insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import (
    NewsEntryModel,
    NewsFeed,
    NewsSource,
    Story,
    StoryCandidate,
    StoryUpdate,
    TopStoryCandidateModel,
)


def _default_story_id(data):
    """Rows without a story id are an update standing alone: its own id
    stands in for the story."""
    if isinstance(data, dict) and not data.get("story_id"):
        return {**data, "story_id": data.get("item_id")}
    return data


class StoryEntryRow(BaseModel):
    entry_id: str
    item_id: str
    story_id: str
    tag_id: str

    _story_id = model_validator(mode="before")(_default_story_id)
    source_id: str
    is_paywalled: bool
    has_content: bool
    date: datetime


class StoryCandidateRow(BaseModel):
    """A candidate row; `item_id` is the row's story update id
    (`story_update_id` in the table) and `story_id` the story it's in."""

    item_id: str
    story_id: str
    candidate_id: str
    tag_id: str
    publisher_count: int
    importance: float
    also_only: bool
    earliest_entry_at: datetime
    latest_entry_at: datetime

    _story_id = model_validator(mode="before")(_default_story_id)


def build_active_story_filter(since: datetime) -> ColumnElement[bool]:
    """A WHERE clause matching every entry of every story update that has an
    entry dated at or after `since`, including that update's older entries.
    The outer query must select from `NewsEntryModel`.

    An update's `latest_entry_at` is its newest entry's date, kept current by
    `api.crud.stories`, so the active set is one range lookup on
    `story_updates` and the outer query only touches those updates' entries
    through `ix_news_entries_story_update_id`, never the full entry history
    (KER-214 was the slow version of this, over `news_entry_tags`).
    """
    active_update_ids = select(StoryUpdate.id).where(
        StoryUpdate.latest_entry_at >= since
    )
    return NewsEntryModel.story_update_id.in_(active_update_ids)


async def select_story_entries(
    since: datetime, db: AsyncSession
) -> list[StoryEntryRow]:
    """Every entry of every story update that has at least one entry dated at
    or after `since` -- including that update's older entries, so a
    long-running story keeps all its publishers and embeddings. An entry's
    tag is its update's tag. `has_content` is true when the extracted text is
    non-blank; the text itself isn't loaded."""
    has_content = func.length(func.btrim(func.coalesce(NewsEntryModel.content, ""))) > 0
    stmt = (
        select(
            NewsEntryModel.id,
            NewsEntryModel.story_update_id,
            StoryUpdate.story_id,
            StoryUpdate.tag_id,
            NewsSource.id,
            NewsSource.is_paywalled,
            has_content,
            NewsEntryModel.date,
        )
        .select_from(NewsEntryModel)
        .join(StoryUpdate, StoryUpdate.id == NewsEntryModel.story_update_id)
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
            story_id=story_id,
            tag_id=tag_id,
            source_id=source_id,
            is_paywalled=is_paywalled,
            has_content=content_present,
            date=date,
        )
        for (
            entry_id,
            item_id,
            story_id,
            tag_id,
            source_id,
            is_paywalled,
            content_present,
            date,
        ) in result.all()
    ]


async def select_story_publisher_counts(since: datetime, db: AsyncSession) -> list[int]:
    """The number of distinct news sources per story update, counting only
    entries dated at or after `since`. Feeds the importance percentile in
    `api.services.story_candidates`."""
    stmt = (
        select(func.count(func.distinct(NewsFeed.news_source_id)))
        .select_from(NewsEntryModel)
        .join(NewsFeed, NewsFeed.id == NewsEntryModel.news_feed_id)
        .where(
            NewsEntryModel.date >= since,
            NewsEntryModel.story_update_id.is_not(None),
        )
        .group_by(NewsEntryModel.story_update_id)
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
            [{**_to_columns(row), "computed_at": computed_at} for row in rows],
        )
    await db.commit()


async def select_story_candidates(db: AsyncSession) -> list[StoryCandidateRow]:
    """Every row of the shared `story_candidates` table, by update id."""
    result = await db.execute(
        select(StoryCandidate).order_by(StoryCandidate.story_update_id)
    )
    return [_from_columns(row) for row in result.scalars().all()]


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
        select(StoryCandidate.candidate_id, StoryCandidate.story_update_id)
        .where(StoryCandidate.candidate_id.in_(candidate_ids))
        .order_by(StoryCandidate.story_update_id)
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
        {**_to_columns(row), "period": period, "computed_at": computed_at}
        for period, rows in sets.items()
        for row in rows
    ]
    if values:
        await db.execute(insert(TopStoryCandidateModel), values)
    await db.commit()


async def select_top_story_candidates(
    period: str, db: AsyncSession
) -> list[StoryCandidateRow]:
    """Every row of `period`'s set in `top_story_candidates`, by update id."""
    result = await db.execute(
        select(TopStoryCandidateModel)
        .where(TopStoryCandidateModel.period == period)
        .order_by(TopStoryCandidateModel.story_update_id)
    )
    return [_from_columns(row) for row in result.scalars().all()]


async def select_top_candidates_computed_at(db: AsyncSession) -> datetime | None:
    """When the last ingest run replaced `top_story_candidates`, or `None` if
    the table is empty."""
    result = await db.execute(select(func.max(TopStoryCandidateModel.computed_at)))
    return result.scalar_one()


def _to_columns(row: StoryCandidateRow) -> dict:
    values = row.model_dump(exclude={"item_id"})
    return {"story_update_id": row.item_id, **values}


def _from_columns(row: StoryCandidate | TopStoryCandidateModel) -> StoryCandidateRow:
    return StoryCandidateRow(
        item_id=row.story_update_id,
        story_id=row.story_id,
        candidate_id=row.candidate_id,
        tag_id=row.tag_id,
        publisher_count=row.publisher_count,
        importance=row.importance,
        also_only=row.also_only,
        earliest_entry_at=row.earliest_entry_at,
        latest_entry_at=row.latest_entry_at,
    )


async def select_story_sources(
    story_ids: list[str], db: AsyncSession
) -> dict[str, dict[str, frozenset[str]]]:
    """For each story in `story_ids`: the distinct news sources of each of
    its updates, over all their articles. Feeds the story boost in
    `api.services.story_candidates`."""
    if not story_ids:
        return {}
    stmt = (
        select(StoryUpdate.story_id, StoryUpdate.id, NewsFeed.news_source_id)
        .join(NewsEntryModel, NewsEntryModel.story_update_id == StoryUpdate.id)
        .join(NewsFeed, NewsFeed.id == NewsEntryModel.news_feed_id)
        .where(StoryUpdate.story_id.in_(story_ids))
        .distinct()
    )
    sources: dict[str, dict[str, set[str]]] = {}
    for story_id, update_id, source_id in (await db.execute(stmt)).all():
        sources.setdefault(story_id, {}).setdefault(update_id, set()).add(source_id)
    return {
        story_id: {update_id: frozenset(ids) for update_id, ids in updates.items()}
        for story_id, updates in sources.items()
    }


class StoryTimelineUpdateRow(BaseModel):
    id: str
    # The update's headline, or its newest article's title when it has none.
    headline: str
    first_entry_at: datetime


class StoryTimelineRow(BaseModel):
    story_id: str
    title: str | None
    # Every update of the story that has articles, oldest first.
    updates: list[StoryTimelineUpdateRow]


async def select_story_timelines(
    story_ids: list[str], db: AsyncSession
) -> dict[str, StoryTimelineRow]:
    """Each story's title and all its updates, for Top stories' period and
    earlier updates (KER-225). Stories without articles are left out."""
    if not story_ids:
        return {}
    titles = dict(
        (
            await db.execute(
                select(Story.id, Story.title).where(Story.id.in_(story_ids))
            )
        ).all()
    )
    rows = (
        await db.execute(
            select(
                StoryUpdate.story_id,
                StoryUpdate.id,
                StoryUpdate.headline,
                StoryUpdate.first_entry_at,
                NewsEntryModel.title,
            )
            .join(NewsEntryModel, NewsEntryModel.story_update_id == StoryUpdate.id)
            .where(StoryUpdate.story_id.in_(story_ids))
            .order_by(NewsEntryModel.date.desc(), NewsEntryModel.id)
        )
    ).all()
    updates: dict[str, dict[str, StoryTimelineUpdateRow]] = {}
    for story_id, update_id, headline, first_entry_at, title in rows:
        # Newest article first, so the first title seen is the update's newest.
        updates.setdefault(story_id, {}).setdefault(
            update_id,
            StoryTimelineUpdateRow(
                id=update_id, headline=headline or title, first_entry_at=first_entry_at
            ),
        )
    return {
        story_id: StoryTimelineRow(
            story_id=story_id,
            title=titles.get(story_id),
            updates=sorted(by_id.values(), key=lambda u: (u.first_entry_at, u.id)),
        )
        for story_id, by_id in updates.items()
    }
