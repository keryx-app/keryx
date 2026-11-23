"""Data-access layer for the `reader_events` table.

At most one row per (user, kind, target, UTC day of `occurred_at`): the
`uq_reader_events_user_kind_target_day` expression index enforces it, and the
inserts here use ON CONFLICT DO NOTHING, so a repeat on the same UTC day is
silently dropped and the first event of the day (with its source) is kept.
The conflict target is left implicit because Postgres can't name an
expression index as an ON CONFLICT constraint; the only other unique index is
the random primary key.
"""

import uuid
from datetime import datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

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
