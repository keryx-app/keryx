"""Unit tests for `api/domains/news/service/entity_search.py`. The crud call
is mocked; its SQL is covered in
tests/integration/api/domains/news/crud/test_entry_entities.py."""

from unittest.mock import AsyncMock, MagicMock, patch

from api.domains.news.service.entity_search import ENTITY_SEARCH_LIMIT, search_entities
from api.domains.news.types import EntitySearchItem


async def test_search_entities_asks_crud_for_at_most_ten_prefix_matches():
    db = MagicMock()
    items = [EntitySearchItem(id="e1", name="NATO", article_count=3)]
    select = AsyncMock(return_value=items)

    with patch(
        "api.domains.news.service.entity_search.select_entities_by_name_prefix", select
    ):
        result = await search_entities("nat", db)

    assert result == items
    select.assert_awaited_once_with("nat", 10, db)
    assert ENTITY_SEARCH_LIMIT == 10
