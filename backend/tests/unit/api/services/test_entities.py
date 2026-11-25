"""Unit tests for `api/services/entities.py`. The crud call is mocked; its
SQL is covered in tests/integration/api/crud/test_entities.py."""

from unittest.mock import AsyncMock, MagicMock, patch

from api.crud.entities import EntitySearchItem
from api.services.entities import ENTITY_SEARCH_LIMIT, search_entities


async def test_search_entities_asks_crud_for_at_most_ten_prefix_matches():
    db = MagicMock()
    items = [EntitySearchItem(id="e1", name="NATO", article_count=3)]
    select = AsyncMock(return_value=items)

    with patch("api.services.entities.select_entities_by_name_prefix", select):
        result = await search_entities("nat", db)

    assert result == items
    select.assert_awaited_once_with("nat", 10, db)
    assert ENTITY_SEARCH_LIMIT == 10
