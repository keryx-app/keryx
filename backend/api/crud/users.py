import logging
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.crud.news import NewsSourceItem
from infrastructure.models.news import NewsSource
from infrastructure.models.user import User

logger = logging.getLogger(__name__)


async def select_user_news_sources(
    user_id: uuid.UUID, db: AsyncSession
) -> list[NewsSourceItem]:
    stmt = (
        select(User).options(selectinload(User.news_sources)).where(User.id == user_id)
    )
    result = await db.execute(stmt)
    user = result.scalar_one()
    return [NewsSourceItem.model_validate(source) for source in user.news_sources]


async def select_news_sources_by_ids(
    news_source_ids: list[str], db: AsyncSession
) -> list[NewsSource]:
    stmt = select(NewsSource).where(NewsSource.id.in_(news_source_ids))
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def update_user_news_sources(
    user_id: uuid.UUID, news_sources: list[NewsSource], db: AsyncSession
) -> list[NewsSourceItem]:
    user_stmt = (
        select(User).options(selectinload(User.news_sources)).where(User.id == user_id)
    )
    user_result = await db.execute(user_stmt)
    user = user_result.scalar_one()

    user.news_sources = news_sources

    await db.commit()
    await db.refresh(user, attribute_names=["news_sources"])

    return [NewsSourceItem.model_validate(source) for source in user.news_sources]
