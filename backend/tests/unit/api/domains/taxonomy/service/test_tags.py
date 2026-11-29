"""Unit tests for the tag and tag-category service
(api/domains/taxonomy/service/tags.py).

`list_tag_categories`, `list_tags`, `get_tag_category`, and `get_tag` are
thin pass-throughs with a single not-found branch, so they're covered here
too, but the crud (data-access) layer is mocked throughout since the
behavior under test is the service's own branching logic, not the database.
"""

from unittest.mock import AsyncMock, Mock, call, patch

import pytest

from api.domains.taxonomy.service.tags import (
    DuplicateTagCategoryNameError,
    DuplicateTagTitleError,
    TagCategoryInUseError,
    TagCategoryNotFoundError,
    TagNotFoundError,
    get_tag,
    get_tag_category,
    list_tag_categories,
    list_tags,
    list_tags_with_category,
    modify_tag,
    modify_tag_category,
    register_tag,
    register_tag_category,
    remove_tag,
    remove_tag_category,
)
from api.domains.taxonomy.types import TagCategoryItem, TagItem, TagWithCategoryItem


def make_category(id_: str, name: str) -> TagCategoryItem:
    return TagCategoryItem(id=id_, name=name)


def make_tag(id_: str, title: str, category_id: str) -> TagItem:
    return TagItem(id=id_, title=title, category_id=category_id)


def make_tag_with_category(
    id_: str, title: str, category: TagCategoryItem
) -> TagWithCategoryItem:
    return TagWithCategoryItem(id=id_, title=title, category=category)


async def test_list_tag_categories_returns_all_categories():
    categories = [make_category("cat-1", "Sports")]
    with patch(
        "api.domains.taxonomy.service.tags.select_tag_categories",
        AsyncMock(return_value=categories),
    ) as mock_select:
        result = await list_tag_categories("db-session")

    assert result == categories
    mock_select.assert_awaited_once_with("db-session")


async def test_get_tag_category_returns_category_when_found():
    category = make_category("cat-1", "Sports")
    with patch(
        "api.domains.taxonomy.service.tags.select_tag_category_by_id",
        AsyncMock(return_value=category),
    ):
        result = await get_tag_category("cat-1", "db-session")

    assert result == category


async def test_get_tag_category_raises_when_missing():
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=None),
        ),
        pytest.raises(TagCategoryNotFoundError) as exc_info,
    ):
        await get_tag_category("cat-1", "db-session")

    assert exc_info.value.tag_category_id == "cat-1"


async def test_register_tag_category_creates_when_name_is_unique():
    created = make_category("cat-1", "Sports")
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_name",
            AsyncMock(return_value=None),
        ) as mock_select,
        patch(
            "api.domains.taxonomy.service.tags.insert_tag_category",
            AsyncMock(return_value=created),
        ) as mock_insert,
    ):
        result = await register_tag_category("Sports", "db-session")

    assert result == created
    mock_select.assert_awaited_once_with("Sports", "db-session")
    mock_insert.assert_awaited_once_with("Sports", "db-session")


async def test_register_tag_category_raises_when_name_already_exists():
    existing = make_category("cat-1", "Sports")
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_name",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.domains.taxonomy.service.tags.insert_tag_category", AsyncMock()
        ) as mock_insert,
        pytest.raises(DuplicateTagCategoryNameError) as exc_info,
    ):
        await register_tag_category("Sports", "db-session")

    assert exc_info.value.name == "Sports"
    mock_insert.assert_not_awaited()


async def test_modify_tag_category_updates_when_found_and_name_unique():
    existing = make_category("cat-1", "Sports")
    updated = make_category("cat-1", "Athletics")
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_name",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.domains.taxonomy.service.tags.update_tag_category",
            AsyncMock(return_value=updated),
        ) as mock_update,
    ):
        result = await modify_tag_category("cat-1", "Athletics", "db-session")

    assert result == updated
    mock_update.assert_awaited_once_with("cat-1", "Athletics", "db-session")


async def test_modify_tag_category_raises_when_category_missing():
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.domains.taxonomy.service.tags.update_tag_category", AsyncMock()
        ) as mock_update,
        pytest.raises(TagCategoryNotFoundError) as exc_info,
    ):
        await modify_tag_category("cat-1", "Athletics", "db-session")

    assert exc_info.value.tag_category_id == "cat-1"
    mock_update.assert_not_awaited()


async def test_modify_tag_category_raises_when_new_name_taken_by_another_category():
    existing = make_category("cat-1", "Sports")
    other = make_category("cat-2", "Athletics")
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_name",
            AsyncMock(return_value=other),
        ),
        patch(
            "api.domains.taxonomy.service.tags.update_tag_category", AsyncMock()
        ) as mock_update,
        pytest.raises(DuplicateTagCategoryNameError) as exc_info,
    ):
        await modify_tag_category("cat-1", "Athletics", "db-session")

    assert exc_info.value.name == "Athletics"
    mock_update.assert_not_awaited()


async def test_modify_tag_category_allows_keeping_its_own_current_name():
    existing = make_category("cat-1", "Sports")
    updated = make_category("cat-1", "Sports")
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_name",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.domains.taxonomy.service.tags.update_tag_category",
            AsyncMock(return_value=updated),
        ) as mock_update,
    ):
        result = await modify_tag_category("cat-1", "Sports", "db-session")

    assert result == updated
    mock_update.assert_awaited_once_with("cat-1", "Sports", "db-session")


async def test_remove_tag_category_deletes_when_found_and_empty():
    existing = make_category("cat-1", "Sports")
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tags_by_category_id",
            AsyncMock(return_value=[]),
        ),
        patch(
            "api.domains.taxonomy.service.tags.delete_tag_category", AsyncMock()
        ) as mock_delete,
    ):
        await remove_tag_category("cat-1", "db-session")

    mock_delete.assert_awaited_once_with("cat-1", "db-session")


async def test_remove_tag_category_raises_when_missing():
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.domains.taxonomy.service.tags.delete_tag_category", AsyncMock()
        ) as mock_delete,
        pytest.raises(TagCategoryNotFoundError) as exc_info,
    ):
        await remove_tag_category("cat-1", "db-session")

    assert exc_info.value.tag_category_id == "cat-1"
    mock_delete.assert_not_awaited()


async def test_remove_tag_category_raises_when_still_in_use():
    existing = make_category("cat-1", "Sports")
    tags_in_category = [make_tag("tag-1", "Football", "cat-1")]
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tags_by_category_id",
            AsyncMock(return_value=tags_in_category),
        ),
        patch(
            "api.domains.taxonomy.service.tags.delete_tag_category", AsyncMock()
        ) as mock_delete,
        pytest.raises(TagCategoryInUseError) as exc_info,
    ):
        await remove_tag_category("cat-1", "db-session")

    assert exc_info.value.tag_category_id == "cat-1"
    mock_delete.assert_not_awaited()


async def test_list_tags_returns_all_tags():
    tags = [make_tag("tag-1", "Football", "cat-1")]
    with patch(
        "api.domains.taxonomy.service.tags.select_tags", AsyncMock(return_value=tags)
    ) as mock_select:
        result = await list_tags("db-session")

    assert result == tags
    mock_select.assert_awaited_once_with("db-session")


async def test_list_tags_with_category_returns_all_tags():
    category = make_category("cat-1", "Sports")
    tags = [make_tag_with_category("tag-1", "Football", category)]
    with patch(
        "api.domains.taxonomy.service.tags.select_tags_with_category",
        AsyncMock(return_value=tags),
    ) as mock_select:
        result = await list_tags_with_category("db-session")

    assert result == tags
    mock_select.assert_awaited_once_with("db-session")


async def test_get_tag_returns_tag_when_found():
    tag = make_tag("tag-1", "Football", "cat-1")
    with patch(
        "api.domains.taxonomy.service.tags.select_tag_by_id",
        AsyncMock(return_value=tag),
    ):
        result = await get_tag("tag-1", "db-session")

    assert result == tag


async def test_get_tag_raises_when_missing():
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_by_id",
            AsyncMock(return_value=None),
        ),
        pytest.raises(TagNotFoundError) as exc_info,
    ):
        await get_tag("tag-1", "db-session")

    assert exc_info.value.tag_id == "tag-1"


async def test_register_tag_creates_when_category_exists_and_title_unique():
    category = make_category("cat-1", "Sports")
    created = make_tag("tag-1", "Football", "cat-1")
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=category),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tag_by_title",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.domains.taxonomy.service.tags.insert_tag",
            AsyncMock(return_value=created),
        ) as mock_insert,
    ):
        result = await register_tag("Football", "cat-1", "db-session")

    assert result == created
    mock_insert.assert_awaited_once_with("Football", "cat-1", "db-session")


async def test_register_tag_raises_when_category_missing():
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.domains.taxonomy.service.tags.insert_tag", AsyncMock()
        ) as mock_insert,
        pytest.raises(TagCategoryNotFoundError) as exc_info,
    ):
        await register_tag("Football", "cat-1", "db-session")

    assert exc_info.value.tag_category_id == "cat-1"
    mock_insert.assert_not_awaited()


async def test_register_tag_raises_when_title_already_exists():
    category = make_category("cat-1", "Sports")
    existing = make_tag("tag-1", "Football", "cat-1")
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=category),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tag_by_title",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.domains.taxonomy.service.tags.insert_tag", AsyncMock()
        ) as mock_insert,
        pytest.raises(DuplicateTagTitleError) as exc_info,
    ):
        await register_tag("Football", "cat-1", "db-session")

    assert exc_info.value.title == "Football"
    mock_insert.assert_not_awaited()


async def test_modify_tag_updates_when_found_category_exists_and_title_unique():
    tag = make_tag("tag-1", "Football", "cat-1")
    category = make_category("cat-2", "Politics")
    updated = make_tag("tag-1", "Soccer", "cat-2")
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_by_id",
            AsyncMock(return_value=tag),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=category),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tag_by_title",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.domains.taxonomy.service.tags.update_tag",
            AsyncMock(return_value=updated),
        ) as mock_update,
    ):
        result = await modify_tag("tag-1", "Soccer", "cat-2", "db-session")

    assert result == updated
    mock_update.assert_awaited_once_with("tag-1", "Soccer", "cat-2", "db-session")


async def test_modify_tag_raises_when_tag_missing():
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_by_id",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.domains.taxonomy.service.tags.update_tag", AsyncMock()
        ) as mock_update,
        pytest.raises(TagNotFoundError) as exc_info,
    ):
        await modify_tag("tag-1", "Soccer", "cat-2", "db-session")

    assert exc_info.value.tag_id == "tag-1"
    mock_update.assert_not_awaited()


async def test_modify_tag_raises_when_category_missing():
    tag = make_tag("tag-1", "Football", "cat-1")
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_by_id",
            AsyncMock(return_value=tag),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.domains.taxonomy.service.tags.update_tag", AsyncMock()
        ) as mock_update,
        pytest.raises(TagCategoryNotFoundError) as exc_info,
    ):
        await modify_tag("tag-1", "Football", "cat-2", "db-session")

    assert exc_info.value.tag_category_id == "cat-2"
    mock_update.assert_not_awaited()


async def test_modify_tag_raises_when_new_title_taken_by_another_tag():
    tag = make_tag("tag-1", "Football", "cat-1")
    category = make_category("cat-1", "Sports")
    other = make_tag("tag-2", "Soccer", "cat-1")
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_by_id",
            AsyncMock(return_value=tag),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=category),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tag_by_title",
            AsyncMock(return_value=other),
        ),
        patch(
            "api.domains.taxonomy.service.tags.update_tag", AsyncMock()
        ) as mock_update,
        pytest.raises(DuplicateTagTitleError) as exc_info,
    ):
        await modify_tag("tag-1", "Soccer", "cat-1", "db-session")

    assert exc_info.value.title == "Soccer"
    mock_update.assert_not_awaited()


async def test_modify_tag_allows_keeping_its_own_current_title():
    tag = make_tag("tag-1", "Football", "cat-1")
    category = make_category("cat-1", "Sports")
    updated = make_tag("tag-1", "Football", "cat-1")
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_by_id",
            AsyncMock(return_value=tag),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tag_category_by_id",
            AsyncMock(return_value=category),
        ),
        patch(
            "api.domains.taxonomy.service.tags.select_tag_by_title",
            AsyncMock(return_value=tag),
        ),
        patch(
            "api.domains.taxonomy.service.tags.update_tag",
            AsyncMock(return_value=updated),
        ) as mock_update,
    ):
        result = await modify_tag("tag-1", "Football", "cat-1", "db-session")

    assert result == updated
    mock_update.assert_awaited_once_with("tag-1", "Football", "cat-1", "db-session")


async def test_remove_tag_unlinks_news_entries_then_deletes_when_found():
    tag = make_tag("tag-1", "Football", "cat-1")
    calls = Mock()
    calls.unlink_tag = AsyncMock()
    calls.delete_tag = AsyncMock()
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_by_id",
            AsyncMock(return_value=tag),
        ),
        patch("api.domains.taxonomy.service.tags.delete_tag", calls.delete_tag),
    ):
        await remove_tag("tag-1", "db-session", unlink_tag=calls.unlink_tag)

    assert calls.mock_calls == [
        call.unlink_tag("tag-1", "db-session"),
        call.delete_tag("tag-1", "db-session"),
    ]


async def test_remove_tag_raises_when_missing():
    unlink_tag = AsyncMock()
    with (
        patch(
            "api.domains.taxonomy.service.tags.select_tag_by_id",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.domains.taxonomy.service.tags.delete_tag", AsyncMock()
        ) as mock_delete,
        pytest.raises(TagNotFoundError) as exc_info,
    ):
        await remove_tag("tag-1", "db-session", unlink_tag=unlink_tag)

    assert exc_info.value.tag_id == "tag-1"
    mock_delete.assert_not_awaited()
    unlink_tag.assert_not_awaited()
