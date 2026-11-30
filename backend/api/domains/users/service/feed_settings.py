"""The reader's feed settings (Settings -> Feed): today only whether All
news hides paywalled articles. The filter itself runs when the feed is
read (api.domains.ranking.service.feed), so changing a setting here needs
no feed rebuild."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.users.crud.feed_settings import (
    select_user_feed_settings,
    update_user_feed_settings,
)
from api.domains.users.types import FeedSettingsItem


async def get_feed_settings(user_id: uuid.UUID, db: AsyncSession) -> FeedSettingsItem:
    return await select_user_feed_settings(user_id, db)


async def set_feed_settings(
    user_id: uuid.UUID, hide_paywalled: bool, db: AsyncSession
) -> FeedSettingsItem:
    return await update_user_feed_settings(user_id, hide_paywalled, db)
