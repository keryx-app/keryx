"""The reader's feed settings (Settings -> Feed): whether All news hides
paywalled articles (KER-267) and whether breaking news is boosted
(KER-262).

`hide_paywalled` filters when the feed is read
(api.domains.ranking.service.feed), so changing it needs no rebuild.
`include_breaking_news` is part of the score, so changing it does:
`set_feed_settings` says so with `changes_ranking`, and the router rebuilds
the feed (users can't import ranking).
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.users.crud.feed_settings import (
    select_user_feed_settings,
    update_user_feed_settings,
)
from api.domains.users.types import FeedSettingsItem, FeedSettingsUpdateItem


async def get_feed_settings(user_id: uuid.UUID, db: AsyncSession) -> FeedSettingsItem:
    return await select_user_feed_settings(user_id, db)


async def set_feed_settings(
    user_id: uuid.UUID,
    db: AsyncSession,
    *,
    hide_paywalled: bool | None = None,
    include_breaking_news: bool | None = None,
) -> FeedSettingsUpdateItem:
    """Saves the settings given (None leaves one as it is)."""
    before = await select_user_feed_settings(user_id, db)
    after = await update_user_feed_settings(
        user_id,
        db,
        hide_paywalled=hide_paywalled,
        include_breaking_news=include_breaking_news,
    )
    return FeedSettingsUpdateItem(
        settings=after,
        changes_ranking=before.include_breaking_news != after.include_breaking_news,
    )
