"""Data access for per-reader briefings (`user_briefings`,
`user_briefing_items`). `api.services.briefings` owns the lifecycle rules.

Locking: `lock_or_create_draft` and `lock_briefing` take a row lock
(`SELECT ... FOR UPDATE`) that lasts until the caller commits, which
`replace_briefing_items` does. `api.services.briefings.open_briefing` takes
the same lock (via `lock_briefing`), so a background rebuild and an open never
interleave.

Every read of `user_briefings` uses `populate_existing`, so a session that
already holds a briefing object always gets the row as it is now.
"""

import uuid
from collections.abc import Sequence
from datetime import datetime
from uuid import uuid4

from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, func, insert, select, union_all, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.briefing import BriefingTier, UserBriefing, UserBriefingItem


class BriefingRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: uuid.UUID
    window_start: datetime
    window_end: datetime
    computed_at: datetime
    opened_at: datetime | None


class BriefingItemRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    candidate_id: str
    merged_item_ids: list[str]
    tier: BriefingTier
    position: int | None
    affinity: float
    importance: float
    publisher_count: int
    matched: dict[str, list[str]]
    why: str | None
    is_new: bool


async def _insert_draft_if_missing(
    user_id: uuid.UUID, now: datetime, db: AsyncSession
) -> None:
    await db.execute(
        pg_insert(UserBriefing)
        .values(
            id=str(uuid4()),
            user_id=user_id,
            window_start=now,
            window_end=now,
            computed_at=now,
        )
        .on_conflict_do_nothing(
            index_elements=[UserBriefing.user_id],
            index_where=UserBriefing.opened_at.is_(None),
        )
    )


async def lock_or_create_draft(
    user_id: uuid.UUID, now: datetime, db: AsyncSession
) -> BriefingRow:
    """The user's draft, created empty (window and `computed_at` = `now`) if
    they have none, and row-locked until the caller commits. Safe under
    concurrency: the partial unique index makes a second insert a no-op.

    If an open commits while the select waits on the lock, the row stops
    being a draft and the select finds nothing. Inserting again then
    creates a fresh draft, so this tries twice."""
    for _ in range(2):
        await _insert_draft_if_missing(user_id, now, db)
        result = await db.execute(
            select(UserBriefing)
            .where(UserBriefing.user_id == user_id, UserBriefing.opened_at.is_(None))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        row = result.scalar_one_or_none()
        if row is not None:
            return BriefingRow.model_validate(row)
    raise RuntimeError(f"Could not lock a draft briefing for user {user_id}")


async def lock_briefing(briefing_id: str, db: AsyncSession) -> BriefingRow | None:
    result = await db.execute(
        select(UserBriefing)
        .where(UserBriefing.id == briefing_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    row = result.scalar_one_or_none()
    return BriefingRow.model_validate(row) if row is not None else None


async def select_draft_briefing(
    user_id: uuid.UUID, db: AsyncSession
) -> BriefingRow | None:
    """The user's draft, without a lock."""
    result = await db.execute(
        select(UserBriefing)
        .where(UserBriefing.user_id == user_id, UserBriefing.opened_at.is_(None))
        .execution_options(populate_existing=True)
    )
    row = result.scalar_one_or_none()
    return BriefingRow.model_validate(row) if row is not None else None


async def update_briefing_opened_at(
    briefing_id: str, opened_at: datetime, db: AsyncSession
) -> BriefingRow:
    """Sets `opened_at` and commits, releasing any row lock."""
    result = await db.execute(
        update(UserBriefing)
        .where(UserBriefing.id == briefing_id)
        .values(opened_at=opened_at)
        .returning(UserBriefing)
        .execution_options(populate_existing=True)
    )
    row = result.scalar_one()
    await db.commit()
    return BriefingRow.model_validate(row)


async def select_latest_opened_briefing(
    user_id: uuid.UUID, db: AsyncSession
) -> BriefingRow | None:
    result = await db.execute(
        select(UserBriefing)
        .where(UserBriefing.user_id == user_id, UserBriefing.opened_at.is_not(None))
        .order_by(UserBriefing.opened_at.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )
    row = result.scalar_one_or_none()
    return BriefingRow.model_validate(row) if row is not None else None


async def select_opened_briefing_before(
    user_id: uuid.UUID, opened_at: datetime, db: AsyncSession
) -> BriefingRow | None:
    result = await db.execute(
        select(UserBriefing)
        .where(
            UserBriefing.user_id == user_id,
            UserBriefing.opened_at.is_not(None),
            UserBriefing.opened_at < opened_at,
        )
        .order_by(UserBriefing.opened_at.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )
    row = result.scalar_one_or_none()
    return BriefingRow.model_validate(row) if row is not None else None


async def select_shown_briefing_items(
    briefing_id: str, db: AsyncSession
) -> list[BriefingItemRow]:
    """The items a reader actually sees (every tier but `none`), by position."""
    result = await db.execute(
        select(UserBriefingItem)
        .where(
            UserBriefingItem.briefing_id == briefing_id,
            UserBriefingItem.tier != BriefingTier.NONE,
        )
        .order_by(UserBriefingItem.position)
    )
    return [BriefingItemRow.model_validate(row) for row in result.scalars().all()]


async def replace_briefing_items(
    briefing_id: str,
    window_start: datetime,
    window_end: datetime,
    computed_at: datetime,
    items: list[BriefingItemRow],
    db: AsyncSession,
) -> None:
    """Sets the briefing's window and `computed_at` and replaces all its
    items, in one transaction, then commits (releasing any row lock)."""
    await db.execute(
        update(UserBriefing)
        .where(UserBriefing.id == briefing_id)
        .values(
            window_start=window_start,
            window_end=window_end,
            computed_at=computed_at,
        )
    )
    await db.execute(
        delete(UserBriefingItem).where(UserBriefingItem.briefing_id == briefing_id)
    )
    if items:
        await db.execute(
            insert(UserBriefingItem),
            [{"briefing_id": briefing_id, **item.model_dump()} for item in items],
        )
    await db.commit()


class TierItemRow(BaseModel):
    candidate_id: str
    publisher_count: int


def _visible_briefings(user_ids: Sequence[uuid.UUID | str] | None = None):
    """Each reader's draft and current (latest opened) briefing: the ones
    `GET /briefings/current` can return. Columns `id`, `user_id`."""
    filters = [UserBriefing.user_id.in_(user_ids)] if user_ids is not None else []
    latest_opened = (
        select(UserBriefing.id, UserBriefing.user_id)
        .where(UserBriefing.opened_at.is_not(None), *filters)
        .distinct(UserBriefing.user_id)
        .order_by(UserBriefing.user_id, UserBriefing.opened_at.desc())
        .subquery()
    )
    drafts = select(UserBriefing.id, UserBriefing.user_id).where(
        UserBriefing.opened_at.is_(None), *filters
    )
    return union_all(
        drafts, select(latest_opened.c.id, latest_opened.c.user_id)
    ).subquery()


async def select_visible_items_in_tiers(
    user_ids: Sequence[uuid.UUID | str], tiers: list[BriefingTier], db: AsyncSession
) -> list[TierItemRow]:
    """Candidates in `tiers` across these users' draft and current
    briefings, once each, with the highest stored publisher count."""
    if not user_ids:
        return []
    visible = _visible_briefings(user_ids)
    result = await db.execute(
        select(
            UserBriefingItem.candidate_id,
            func.max(UserBriefingItem.publisher_count).label("publisher_count"),
        )
        .select_from(UserBriefingItem)
        .join(visible, visible.c.id == UserBriefingItem.briefing_id)
        .where(UserBriefingItem.tier.in_(tiers))
        .group_by(UserBriefingItem.candidate_id)
        .order_by(UserBriefingItem.candidate_id)
    )
    return [
        TierItemRow(candidate_id=row.candidate_id, publisher_count=row.publisher_count)
        for row in result.all()
    ]


async def select_readers_showing_candidates(
    candidate_ids: list[str], db: AsyncSession
) -> dict[uuid.UUID, list[str]]:
    """Which of `candidate_ids` each reader sees (tier other than `none`) in
    their draft or current briefing."""
    if not candidate_ids:
        return {}
    visible = _visible_briefings()
    result = await db.execute(
        select(visible.c.user_id, UserBriefingItem.candidate_id)
        .select_from(UserBriefingItem)
        .join(visible, visible.c.id == UserBriefingItem.briefing_id)
        .where(
            UserBriefingItem.candidate_id.in_(candidate_ids),
            UserBriefingItem.tier != BriefingTier.NONE,
        )
        .distinct()
        .order_by(visible.c.user_id, UserBriefingItem.candidate_id)
    )
    readers: dict[uuid.UUID, list[str]] = {}
    for user_id, candidate_id in result.all():
        readers.setdefault(user_id, []).append(candidate_id)
    return readers
