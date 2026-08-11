import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.tags import TagWithCategoryItem
from api.crud.users import select_tags_by_ids, select_user_tags, update_user_tags

logger = logging.getLogger(__name__)


class UnknownTagsError(ValueError):
    def __init__(self, unknown_ids: set[str]):
        self.unknown_ids = unknown_ids
        super().__init__(f"Unknown tag ids: {sorted(unknown_ids)}")


async def list_selected_tags(
    user_id: uuid.UUID, db: AsyncSession
) -> list[TagWithCategoryItem]:
    return await select_user_tags(user_id, db)


async def subscribe_to_tags(
    user_id: uuid.UUID, tag_ids: list[str], db: AsyncSession
) -> list[TagWithCategoryItem]:
    tags = await select_tags_by_ids(tag_ids, db)

    unknown_ids = set(tag_ids) - {tag.id for tag in tags}
    if unknown_ids:
        raise UnknownTagsError(unknown_ids)

    return await update_user_tags(user_id, tags, db)
