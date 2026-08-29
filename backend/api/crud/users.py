import logging
import uuid

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.crud.tags import TagWithCategoryItem
from infrastructure.models.news import Tag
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


async def select_muted_tag_ids(user_id: uuid.UUID, db: AsyncSession) -> list[str]:
    stmt = select(selected_tags.c.tag_id).where(
        selected_tags.c.user_id == user_id,
        selected_tags.c.preference == TagPreference.MUTED,
    )
    result = await db.execute(stmt)
    return [row.tag_id for row in result]


async def replace_user_tag_preferences(
    user_id: uuid.UUID,
    preferences: dict[str, TagPreference],
    db: AsyncSession,
) -> None:
    """Replaces every stored preference row for the user in one transaction.

    `normal` entries are dropped rather than stored -- absence *is* normal --
    so only `muted` / `priority` rows are inserted.
    """
    await db.execute(delete(selected_tags).where(selected_tags.c.user_id == user_id))
    rows = [
        {"user_id": user_id, "tag_id": tag_id, "preference": preference}
        for tag_id, preference in preferences.items()
        if preference != TagPreference.NORMAL
    ]
    if rows:
        await db.execute(insert(selected_tags), rows)
    await db.commit()


async def select_user_tags(
    user_id: uuid.UUID, db: AsyncSession
) -> list[TagWithCategoryItem]:
    stmt = (
        select(User)
        .options(selectinload(User.tags).selectinload(Tag.category))
        .where(User.id == user_id)
    )
    result = await db.execute(stmt)
    user = result.scalar_one()
    return [TagWithCategoryItem.model_validate(tag) for tag in user.tags]


async def select_tags_by_ids(tag_ids: list[str], db: AsyncSession) -> list[Tag]:
    """Eagerly loads `Tag.category` -- `update_user_tags` assigns the
    returned rows straight onto `User.tags` and later reads `.category` off
    them via the session's identity map, and an unloaded relationship
    accessed outside an explicit load raises `MissingGreenlet` in an async
    session."""
    stmt = select(Tag).options(selectinload(Tag.category)).where(Tag.id.in_(tag_ids))
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def update_user_tags(
    user_id: uuid.UUID, tags: list[Tag], db: AsyncSession
) -> list[TagWithCategoryItem]:
    user_stmt = (
        select(User)
        .options(selectinload(User.tags).selectinload(Tag.category))
        .where(User.id == user_id)
    )
    user_result = await db.execute(user_stmt)
    user = user_result.scalar_one()

    user.tags = tags

    await db.commit()
    await db.refresh(user, attribute_names=["tags"])

    return [TagWithCategoryItem.model_validate(tag) for tag in user.tags]
