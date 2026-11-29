import logging
import uuid
from datetime import datetime

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.user import AccessToken, TagPreference, User, selected_tags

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


async def select_active_user_ids(since: datetime, db: AsyncSession) -> list[uuid.UUID]:
    """Users who logged in at or after `since`, judged by their access
    tokens' `created_at`. Login tokens expire after
    `AUTH_TOKEN_LIFETIME_SECONDS` (7 days, api/auth.py), so anyone using the
    app logs in at least that often. Expired tokens stay in `access_tokens`
    (only logout deletes one), which is what lets a window look further back
    than one token's lifetime. Sorted for a stable step order."""
    stmt = (
        select(AccessToken.user_id)
        .where(AccessToken.created_at >= since)
        .distinct()
        .order_by(AccessToken.user_id)
    )
    result = await db.execute(stmt)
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


async def update_user_last_seen_at(
    user_id: uuid.UUID, now: datetime, db: AsyncSession
) -> datetime | None:
    """Sets the reader's `last_seen_at` to `now` and returns the value it
    replaced (None on the first call), in one statement: an
    `UPDATE ... FROM (SELECT ... FOR UPDATE) RETURNING` that reads the old
    value under a row lock, so two concurrent calls each get a distinct
    previous time. Commits."""
    previous = (
        select(User.id, User.last_seen_at)
        .where(User.id == user_id)
        .with_for_update()
        .subquery()
    )
    result = await db.execute(
        update(User)
        .where(User.id == previous.c.id)
        .values(last_seen_at=now)
        .returning(previous.c.last_seen_at)
    )
    old = result.scalar_one_or_none()
    await db.commit()
    return old


async def replace_user_tag_preferences(
    user_id: uuid.UUID,
    preferences: dict[str, TagPreference],
    db: AsyncSession,
) -> None:
    """Replaces every stored preference row for the user in one transaction.

    `normal` entries are dropped rather than stored -- absence *is* normal --
    so only `muted` / `priority` rows are inserted. Also stamps
    `User.preferences_updated_at` to now, unconditionally, recording when
    the reader last changed their feed preferences -- this is one of two
    places that column is ever written (see
    `crud.region_preferences.replace_region_preferences`). It advances on every
    real call here, even one that ends up storing nothing (e.g. every tag
    set back to `normal`). Nothing reads it since the on-demand summary's
    staleness check was removed in KER-183.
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


async def select_tag_preferences_for_tags(
    tag_ids: list[str], db: AsyncSession
) -> list[tuple[uuid.UUID, str, TagPreference]]:
    """`(user_id, tag_id, preference)` for every stored `selected_tags` row
    whose `tag_id` is in `tag_ids` -- used by the merge-tags migration
    (api.services.tag_merging) to gather every affected user's preference
    across a whole merge group in one query, before resolving each user's
    merged preference."""
    stmt = select(
        selected_tags.c.user_id, selected_tags.c.tag_id, selected_tags.c.preference
    ).where(selected_tags.c.tag_id.in_(tag_ids))
    result = await db.execute(stmt)
    return [(row.user_id, row.tag_id, TagPreference(row.preference)) for row in result]


async def upsert_tag_preference(
    user_id: uuid.UUID, tag_id: str, preference: TagPreference, db: AsyncSession
) -> None:
    """Inserts a single `selected_tags` row, or overwrites its `preference`
    if one already exists for `(user_id, tag_id)` -- used by the merge-tags
    migration to write each user's resolved merged preference onto the
    target tag, safely re-runnable if a previous attempt already wrote it.
    """
    stmt = (
        pg_insert(selected_tags)
        .values(user_id=user_id, tag_id=tag_id, preference=preference)
        .on_conflict_do_update(
            index_elements=[selected_tags.c.tag_id, selected_tags.c.user_id],
            set_={"preference": preference},
        )
    )
    await db.execute(stmt)
    await db.commit()


async def delete_tag_preferences_for_tags(tag_ids: list[str], db: AsyncSession) -> None:
    """Deletes every `selected_tags` row for any tag in `tag_ids` -- used by
    the merge-tags migration to clear out source tags' preference rows once
    merged onto (or, for an outright tag removal, simply dropped in favor
    of) the target."""
    if not tag_ids:
        return
    await db.execute(delete(selected_tags).where(selected_tags.c.tag_id.in_(tag_ids)))
    await db.commit()
