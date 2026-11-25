"""Data-access layer for the `reader_events` table.

At most one row per (user, kind, target, UTC day of `occurred_at`): the
`uq_reader_events_user_kind_target_day` expression index enforces it, and the
inserts here use ON CONFLICT DO NOTHING, so a repeat on the same UTC day is
silently dropped and the first event of the day (with its source) is kept.
The conflict target is left implicit because Postgres can't name an
expression index as an ON CONFLICT constraint; the only other unique index is
the random primary key.

The reads at the bottom serve the daily `learn-entity-signals` job
(KER-197). They only count; the weight rules live in
`api/services/entity_signal_rules.py`.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import distinct, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import (
    NewsEntryModel,
    news_entry_entities,
    news_group_entries,
)
from infrastructure.models.user import ReaderEvent, ReaderEventKind, ReaderEventSource


async def _insert_reader_event(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    kind: ReaderEventKind,
    source: ReaderEventSource,
    occurred_at: datetime,
    entry_id: str | None = None,
    item_id: str | None = None,
) -> None:
    if occurred_at.tzinfo is None:
        raise ValueError("occurred_at must be timezone-aware")
    stmt = (
        insert(ReaderEvent)
        .values(
            user_id=user_id,
            kind=kind,
            source=source,
            entry_id=entry_id,
            item_id=item_id,
            occurred_at=occurred_at,
        )
        .on_conflict_do_nothing()
    )
    await db.execute(stmt)
    await db.commit()


async def insert_entry_open(
    user_id: uuid.UUID,
    entry_id: str,
    source: ReaderEventSource,
    occurred_at: datetime,
    db: AsyncSession,
) -> None:
    """Records that the user opened the news entry, unless they already
    opened it earlier on the same UTC day."""
    await _insert_reader_event(
        db,
        user_id=user_id,
        kind=ReaderEventKind.OPEN,
        source=source,
        occurred_at=occurred_at,
        entry_id=entry_id,
    )


async def insert_story_expand(
    user_id: uuid.UUID,
    item_id: str,
    source: ReaderEventSource,
    occurred_at: datetime,
    db: AsyncSession,
) -> None:
    """Records that the user expanded the story (a `NewsGroup.id` or a
    standalone `NewsEntryModel.id`), unless they already expanded it earlier
    on the same UTC day."""
    await _insert_reader_event(
        db,
        user_id=user_id,
        kind=ReaderEventKind.EXPAND,
        source=source,
        occurred_at=occurred_at,
        item_id=item_id,
    )


class EntityOpenStatsRow(BaseModel):
    """One entity's open counts for one reader since a cutoff. See
    `select_entity_open_stats`."""

    entity_id: str
    opened_entries: int
    stories: int
    first_opened_at: datetime
    last_opened_at: datetime
    published_entries: int


def _opens_since(user_id: uuid.UUID, since: datetime):
    return (
        select(ReaderEvent.entry_id, ReaderEvent.occurred_at)
        .where(
            ReaderEvent.user_id == user_id,
            ReaderEvent.kind == ReaderEventKind.OPEN,
            ReaderEvent.occurred_at >= since,
        )
        .subquery("opens")
    )


async def select_user_ids_with_opens_since(
    since: datetime, db: AsyncSession
) -> list[uuid.UUID]:
    """Readers with at least one `open` at or after `since`, sorted for a
    stable step order."""
    stmt = (
        select(ReaderEvent.user_id)
        .where(
            ReaderEvent.kind == ReaderEventKind.OPEN, ReaderEvent.occurred_at >= since
        )
        .distinct()
        .order_by(ReaderEvent.user_id)
    )
    result = await db.execute(stmt)
    return [row[0] for row in result]


async def count_opened_entries_since(
    user_id: uuid.UUID, since: datetime, db: AsyncSession
) -> int:
    """How many distinct articles the reader opened at or after `since`."""
    opens = _opens_since(user_id, since)
    stmt = select(func.count(distinct(opens.c.entry_id)))
    return (await db.execute(stmt)).scalar_one()


async def select_entity_open_stats(
    user_id: uuid.UUID, since: datetime, until: datetime, db: AsyncSession
) -> list[EntityOpenStatsRow]:
    """For every entity on an article the reader opened at or after `since`:
    how many distinct articles they opened with it, across how many stories
    (the entry's news group, or the entry itself when ungrouped), their
    first and last open, and how many articles published at or after
    `since` and before `until` mention it. Sorted by entity id."""
    opens = _opens_since(user_id, since)
    story_key = func.coalesce(news_group_entries.c.news_group_id, opens.c.entry_id)
    per_entity = (
        select(
            news_entry_entities.c.entity_id,
            func.count(distinct(opens.c.entry_id)).label("opened_entries"),
            func.count(distinct(story_key)).label("stories"),
            func.min(opens.c.occurred_at).label("first_opened_at"),
            func.max(opens.c.occurred_at).label("last_opened_at"),
        )
        .select_from(opens)
        .join(
            news_entry_entities,
            news_entry_entities.c.news_entry_id == opens.c.entry_id,
        )
        .outerjoin(
            news_group_entries,
            news_group_entries.c.news_entry_id == opens.c.entry_id,
        )
        .group_by(news_entry_entities.c.entity_id)
        .subquery("per_entity")
    )
    published_links = news_entry_entities.alias("published_links")
    published = (
        select(
            published_links.c.entity_id,
            func.count().label("published_entries"),
        )
        .join(NewsEntryModel, NewsEntryModel.id == published_links.c.news_entry_id)
        .where(
            NewsEntryModel.date >= since,
            NewsEntryModel.date < until,
            published_links.c.entity_id.in_(select(per_entity.c.entity_id)),
        )
        .group_by(published_links.c.entity_id)
        .subquery("published")
    )
    stmt = (
        select(
            per_entity.c.entity_id,
            per_entity.c.opened_entries,
            per_entity.c.stories,
            per_entity.c.first_opened_at,
            per_entity.c.last_opened_at,
            func.coalesce(published.c.published_entries, 0).label("published_entries"),
        )
        .outerjoin(published, published.c.entity_id == per_entity.c.entity_id)
        .order_by(per_entity.c.entity_id)
    )
    result = await db.execute(stmt)
    return [EntityOpenStatsRow.model_validate(row._asdict()) for row in result]
