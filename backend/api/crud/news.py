from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
import logging

from infrastructure.models.news import NewsEntryModel


logger = logging.getLogger(__name__)


class NewsItem(BaseModel):
    title: str
    link: str
    pub_date: str
    external_id: str


async def create_news_items(
    news_items: list[NewsItem], db: AsyncSession
) -> list[NewsItem]:
    if not news_items:
        return []

    items_by_external_id = {item.external_id: item for item in news_items}

    stmt = (
        insert(NewsEntryModel)
        .values(
            [
                {
                    "title": item.title,
                    "url": item.link,
                    "date": item.pub_date,
                    "external_id": item.external_id,
                }
                for item in news_items
            ]
        )
        .on_conflict_do_nothing(index_elements=["external_id"])
        .returning(NewsEntryModel.external_id)
    )
    result = await db.execute(stmt)
    await db.commit()

    created_items = [items_by_external_id[external_id] for (external_id,) in result]
    logger.info(
        "Created %d new news items (%d skipped due to existing external_id)",
        len(created_items),
        len(news_items) - len(created_items),
    )

    return created_items
