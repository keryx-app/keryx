"""SQL for the reader's feed settings, stored as columns on `users`."""

import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.users.types import FeedSettingsItem
from infrastructure.models.user import User

_COLUMNS = (User.hide_paywalled, User.include_breaking_news)


def _item(row) -> FeedSettingsItem:
    return FeedSettingsItem(
        hide_paywalled=row.hide_paywalled,
        include_breaking_news=row.include_breaking_news,
    )


async def select_user_feed_settings(
    user_id: uuid.UUID, db: AsyncSession
) -> FeedSettingsItem:
    row = (await db.execute(select(*_COLUMNS).where(User.id == user_id))).one()
    return _item(row)


async def update_user_feed_settings(
    user_id: uuid.UUID,
    db: AsyncSession,
    *,
    hide_paywalled: bool | None = None,
    include_breaking_news: bool | None = None,
) -> FeedSettingsItem:
    """Saves the settings that aren't None, leaves the rest, and returns
    them all as stored. Commits."""
    values = {
        name: value
        for name, value in (
            ("hide_paywalled", hide_paywalled),
            ("include_breaking_news", include_breaking_news),
        )
        if value is not None
    }
    if not values:
        return await select_user_feed_settings(user_id, db)
    row = (
        await db.execute(
            update(User).where(User.id == user_id).values(**values).returning(*_COLUMNS)
        )
    ).one()
    await db.commit()
    return _item(row)
