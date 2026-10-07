import logging
import uuid
from datetime import datetime

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.user import TagPreference, User, selected_tags

logger = logging.getLogger(__name__)


async def select_user_tag_preferences(
    user_id: uuid.UUID, db: AsyncSession
) -> dict[str, TagPreference]:
    """`{tag_id: preference}` for the user's stored rows.

    Only `muted` / `priority` are ever stored (see
    `replace_user_tag_preferences`); a tag missing from the result is
    `normal`.
    """
    stmt = select(selected_tags.c.tag_id, selected_tags.c.preference).where(
        selected_tags.c.user_id == user_id
    )
    result = await db.execute(stmt)
    return {row.tag_id: TagPreference(row.preference) for row in result}


async def select_all_user_ids(db: AsyncSession) -> list[uuid.UUID]:
    result = await db.execute(select(User.id))
    return [row[0] for row in result.fetchall()]


async def select_muted_tag_ids(user_id: uuid.UUID, db: AsyncSession) -> list[str]:
    stmt = select(selected_tags.c.tag_id).where(
        selected_tags.c.user_id == user_id,
        selected_tags.c.preference == TagPreference.MUTED,
    )
    result = await db.execute(stmt)
    return [row.tag_id for row in result]


async def set_user_onboarding_completed(user_id: uuid.UUID, db: AsyncSession) -> None:
    """Mark the user as having finished (or skipped) topic onboarding.

    Idempotent -- calling it again is a harmless no-op write.
    """
    await db.execute(
        update(User).where(User.id == user_id).values(has_completed_onboarding=True)
    )
    await db.commit()


async def replace_user_tag_preferences(
    user_id: uuid.UUID,
    preferences: dict[str, TagPreference],
    db: AsyncSession,
) -> None:
    """Replaces every stored preference row for the user in one transaction.

    `normal` entries are dropped rather than stored -- absence *is* normal --
    so only `muted` / `priority` rows are inserted. Also stamps
    `User.preferences_updated_at` to now, unconditionally -- this is one of
    two places that column is ever written (see
    `api.crud.regions.replace_region_preferences`), and the summary digest's
    staleness check (api.services.summaries) relies on it always advancing
    on a real call here, even one that ends up storing nothing (e.g. every
    tag set back to `normal`).
    """
    await db.execute(delete(selected_tags).where(selected_tags.c.user_id == user_id))
    rows = [
        {"user_id": user_id, "tag_id": tag_id, "preference": preference}
        for tag_id, preference in preferences.items()
        if preference != TagPreference.NORMAL
    ]
    if rows:
        await db.execute(insert(selected_tags), rows)
    await db.execute(
        update(User).where(User.id == user_id).values(preferences_updated_at=func.now())
    )
    await db.commit()


async def select_user_by_id(user_id: uuid.UUID, db: AsyncSession) -> User | None:
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def update_user_last_seen_at(
    user_id: uuid.UUID, now: datetime, db: AsyncSession
) -> None:
    """Sets `User.last_seen_at`. Only ever called from
    `api.services.summaries.trigger_summary_generation`, after that
    function has already read the *previous* value for its window
    calculation -- see that function's docstring for why the read must
    happen first."""
    await db.execute(update(User).where(User.id == user_id).values(last_seen_at=now))
    await db.commit()
