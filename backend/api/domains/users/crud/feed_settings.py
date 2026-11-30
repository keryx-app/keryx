"""SQL for the reader's feed settings, stored as columns on `users`."""

import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.users.types import FeedSettingsItem
from infrastructure.models.user import User


async def select_user_feed_settings(
    user_id: uuid.UUID, db: AsyncSession
) -> FeedSettingsItem:
    hide_paywalled = await db.scalar(
        select(User.hide_paywalled).where(User.id == user_id)
    )
    return FeedSettingsItem(hide_paywalled=bool(hide_paywalled))


async def update_user_feed_settings(
    user_id: uuid.UUID, hide_paywalled: bool, db: AsyncSession
) -> FeedSettingsItem:
    """Saves the settings and returns them as stored. Commits."""
    stored = await db.scalar(
        update(User)
        .where(User.id == user_id)
        .values(hide_paywalled=hide_paywalled)
        .returning(User.hide_paywalled)
    )
    await db.commit()
    return FeedSettingsItem(hide_paywalled=bool(stored))
