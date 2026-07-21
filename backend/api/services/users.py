import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import NewsSourceItem
from api.crud.users import (
    select_news_sources_by_ids,
    select_user_news_sources,
    update_user_news_sources,
)

logger = logging.getLogger(__name__)


class UnknownNewsSourcesError(ValueError):
    def __init__(self, unknown_ids: set[str]):
        self.unknown_ids = unknown_ids
        super().__init__(f"Unknown news source ids: {sorted(unknown_ids)}")


async def list_subscribed_news_sources(
    user_id: uuid.UUID, db: AsyncSession
) -> list[NewsSourceItem]:
    return await select_user_news_sources(user_id, db)


async def subscribe_to_news_sources(
    user_id: uuid.UUID, news_source_ids: list[str], db: AsyncSession
) -> list[NewsSourceItem]:
    sources = await select_news_sources_by_ids(news_source_ids, db)

    unknown_ids = set(news_source_ids) - {source.id for source in sources}
    if unknown_ids:
        raise UnknownNewsSourcesError(unknown_ids)

    return await update_user_news_sources(user_id, sources, db)
