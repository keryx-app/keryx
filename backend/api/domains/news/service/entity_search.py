"""Finding entities by name (KER-191). The settings page searches with this
so a reader can find an entity to follow (`GET /entities?q=`)."""

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.news.crud.entry_entities import select_entities_by_name_prefix
from api.domains.news.types import EntitySearchItem

ENTITY_SEARCH_LIMIT = 10


async def search_entities(query: str, db: AsyncSession) -> list[EntitySearchItem]:
    """Up to `ENTITY_SEARCH_LIMIT` entities whose name starts with `query`,
    ignoring case, with the most-covered entities first."""
    return await select_entities_by_name_prefix(query, ENTITY_SEARCH_LIMIT, db)
