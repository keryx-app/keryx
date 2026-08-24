"""Unit tests for the Tag/TagCategory service functions (api/services/tags.py).

`list_tag_categories`, `list_tags`, `get_tag_category`, and `get_tag` are
thin pass-throughs with a single not-found branch, so they're covered here
too, but the crud (data-access) layer is mocked throughout since the
behavior under test is the service's own branching logic, not the database.
"""

from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from api.crud.tags import (
    TagCategoryItem,
    TagDistributionItem,
    TagItem,
    TagWithCategoryItem,
)
from api.services.tags import (
    DuplicateTagCategoryNameError,
    DuplicateTagTitleError,
    InvalidDateRangeError,
    TagCategoryInUseError,
    TagCategoryNotFoundError,
    TagNotFoundError,
    get_tag,
    get_tag_category,
    get_tagging_health,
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
from infrastructure.models.news import ClassificationStatus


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
        "api.services.tags.select_tag_categories", AsyncMock(return_value=categories)
    ) as mock_select:
        result = await list_tag_categories("db-session")

    assert result == categories
    mock_select.assert_awaited_once_with("db-session")


async def test_get_tag_category_returns_category_when_found():
    category = make_category("cat-1", "Sports")
    with patch(
        "api.services.tags.select_tag_category_by_id", AsyncMock(return_value=category)
    ):
        result = await get_tag_category("cat-1", "db-session")

    assert result == category


async def test_get_tag_category_raises_when_missing():
    with (
        patch(
            "api.services.tags.select_tag_category_by_id", AsyncMock(return_value=None)
        ),
        pytest.raises(TagCategoryNotFoundError) as exc_info,
    ):
        await get_tag_category("cat-1", "db-session")

    assert exc_info.value.tag_category_id == "cat-1"


async def test_register_tag_category_creates_when_name_is_unique():
    created = make_category("cat-1", "Sports")
    with (
        patch(
            "api.services.tags.select_tag_category_by_name",
            AsyncMock(return_value=None),
        ) as mock_select,
        patch(
            "api.services.tags.insert_tag_category", AsyncMock(return_value=created)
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
            "api.services.tags.select_tag_category_by_name",
            AsyncMock(return_value=existing),
        ),
        patch("api.services.tags.insert_tag_category", AsyncMock()) as mock_insert,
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
            "api.services.tags.select_tag_category_by_id",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.services.tags.select_tag_category_by_name",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.services.tags.update_tag_category", AsyncMock(return_value=updated)
        ) as mock_update,
    ):
        result = await modify_tag_category("cat-1", "Athletics", "db-session")

    assert result == updated
    mock_update.assert_awaited_once_with("cat-1", "Athletics", "db-session")


async def test_modify_tag_category_raises_when_category_missing():
    with (
        patch(
            "api.services.tags.select_tag_category_by_id", AsyncMock(return_value=None)
        ),
        patch("api.services.tags.update_tag_category", AsyncMock()) as mock_update,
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
            "api.services.tags.select_tag_category_by_id",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.services.tags.select_tag_category_by_name",
            AsyncMock(return_value=other),
        ),
        patch("api.services.tags.update_tag_category", AsyncMock()) as mock_update,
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
            "api.services.tags.select_tag_category_by_id",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.services.tags.select_tag_category_by_name",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.services.tags.update_tag_category", AsyncMock(return_value=updated)
        ) as mock_update,
    ):
        result = await modify_tag_category("cat-1", "Sports", "db-session")

    assert result == updated
    mock_update.assert_awaited_once_with("cat-1", "Sports", "db-session")


async def test_remove_tag_category_deletes_when_found_and_empty():
    existing = make_category("cat-1", "Sports")
    with (
        patch(
            "api.services.tags.select_tag_category_by_id",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.services.tags.select_tags_by_category_id", AsyncMock(return_value=[])
        ),
        patch("api.services.tags.delete_tag_category", AsyncMock()) as mock_delete,
    ):
        await remove_tag_category("cat-1", "db-session")

    mock_delete.assert_awaited_once_with("cat-1", "db-session")


async def test_remove_tag_category_raises_when_missing():
    with (
        patch(
            "api.services.tags.select_tag_category_by_id", AsyncMock(return_value=None)
        ),
        patch("api.services.tags.delete_tag_category", AsyncMock()) as mock_delete,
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
            "api.services.tags.select_tag_category_by_id",
            AsyncMock(return_value=existing),
        ),
        patch(
            "api.services.tags.select_tags_by_category_id",
            AsyncMock(return_value=tags_in_category),
        ),
        patch("api.services.tags.delete_tag_category", AsyncMock()) as mock_delete,
        pytest.raises(TagCategoryInUseError) as exc_info,
    ):
        await remove_tag_category("cat-1", "db-session")

    assert exc_info.value.tag_category_id == "cat-1"
    mock_delete.assert_not_awaited()


async def test_list_tags_returns_all_tags():
    tags = [make_tag("tag-1", "Football", "cat-1")]
    with patch(
        "api.services.tags.select_tags", AsyncMock(return_value=tags)
    ) as mock_select:
        result = await list_tags("db-session")

    assert result == tags
    mock_select.assert_awaited_once_with("db-session")


async def test_list_tags_with_category_returns_all_tags():
    category = make_category("cat-1", "Sports")
    tags = [make_tag_with_category("tag-1", "Football", category)]
    with patch(
        "api.services.tags.select_tags_with_category", AsyncMock(return_value=tags)
    ) as mock_select:
        result = await list_tags_with_category("db-session")

    assert result == tags
    mock_select.assert_awaited_once_with("db-session")


async def test_get_tag_returns_tag_when_found():
    tag = make_tag("tag-1", "Football", "cat-1")
    with patch("api.services.tags.select_tag_by_id", AsyncMock(return_value=tag)):
        result = await get_tag("tag-1", "db-session")

    assert result == tag


async def test_get_tag_raises_when_missing():
    with (
        patch("api.services.tags.select_tag_by_id", AsyncMock(return_value=None)),
        pytest.raises(TagNotFoundError) as exc_info,
    ):
        await get_tag("tag-1", "db-session")

    assert exc_info.value.tag_id == "tag-1"


async def test_register_tag_creates_when_category_exists_and_title_unique():
    category = make_category("cat-1", "Sports")
    created = make_tag("tag-1", "Football", "cat-1")
    with (
        patch(
            "api.services.tags.select_tag_category_by_id",
            AsyncMock(return_value=category),
        ),
        patch("api.services.tags.select_tag_by_title", AsyncMock(return_value=None)),
        patch(
            "api.services.tags.insert_tag", AsyncMock(return_value=created)
        ) as mock_insert,
    ):
        result = await register_tag("Football", "cat-1", "db-session")

    assert result == created
    mock_insert.assert_awaited_once_with("Football", "cat-1", "db-session")


async def test_register_tag_raises_when_category_missing():
    with (
        patch(
            "api.services.tags.select_tag_category_by_id", AsyncMock(return_value=None)
        ),
        patch("api.services.tags.insert_tag", AsyncMock()) as mock_insert,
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
            "api.services.tags.select_tag_category_by_id",
            AsyncMock(return_value=category),
        ),
        patch(
            "api.services.tags.select_tag_by_title", AsyncMock(return_value=existing)
        ),
        patch("api.services.tags.insert_tag", AsyncMock()) as mock_insert,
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
        patch("api.services.tags.select_tag_by_id", AsyncMock(return_value=tag)),
        patch(
            "api.services.tags.select_tag_category_by_id",
            AsyncMock(return_value=category),
        ),
        patch("api.services.tags.select_tag_by_title", AsyncMock(return_value=None)),
        patch(
            "api.services.tags.update_tag", AsyncMock(return_value=updated)
        ) as mock_update,
    ):
        result = await modify_tag("tag-1", "Soccer", "cat-2", "db-session")

    assert result == updated
    mock_update.assert_awaited_once_with("tag-1", "Soccer", "cat-2", "db-session")


async def test_modify_tag_raises_when_tag_missing():
    with (
        patch("api.services.tags.select_tag_by_id", AsyncMock(return_value=None)),
        patch("api.services.tags.update_tag", AsyncMock()) as mock_update,
        pytest.raises(TagNotFoundError) as exc_info,
    ):
        await modify_tag("tag-1", "Soccer", "cat-2", "db-session")

    assert exc_info.value.tag_id == "tag-1"
    mock_update.assert_not_awaited()


async def test_modify_tag_raises_when_category_missing():
    tag = make_tag("tag-1", "Football", "cat-1")
    with (
        patch("api.services.tags.select_tag_by_id", AsyncMock(return_value=tag)),
        patch(
            "api.services.tags.select_tag_category_by_id", AsyncMock(return_value=None)
        ),
        patch("api.services.tags.update_tag", AsyncMock()) as mock_update,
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
        patch("api.services.tags.select_tag_by_id", AsyncMock(return_value=tag)),
        patch(
            "api.services.tags.select_tag_category_by_id",
            AsyncMock(return_value=category),
        ),
        patch("api.services.tags.select_tag_by_title", AsyncMock(return_value=other)),
        patch("api.services.tags.update_tag", AsyncMock()) as mock_update,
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
        patch("api.services.tags.select_tag_by_id", AsyncMock(return_value=tag)),
        patch(
            "api.services.tags.select_tag_category_by_id",
            AsyncMock(return_value=category),
        ),
        patch("api.services.tags.select_tag_by_title", AsyncMock(return_value=tag)),
        patch(
            "api.services.tags.update_tag", AsyncMock(return_value=updated)
        ) as mock_update,
    ):
        result = await modify_tag("tag-1", "Football", "cat-1", "db-session")

    assert result == updated
    mock_update.assert_awaited_once_with("tag-1", "Football", "cat-1", "db-session")


async def test_remove_tag_deletes_when_found():
    tag = make_tag("tag-1", "Football", "cat-1")
    with (
        patch("api.services.tags.select_tag_by_id", AsyncMock(return_value=tag)),
        patch("api.services.tags.delete_tag", AsyncMock()) as mock_delete,
    ):
        await remove_tag("tag-1", "db-session")

    mock_delete.assert_awaited_once_with("tag-1", "db-session")


async def test_remove_tag_raises_when_missing():
    with (
        patch("api.services.tags.select_tag_by_id", AsyncMock(return_value=None)),
        patch("api.services.tags.delete_tag", AsyncMock()) as mock_delete,
        pytest.raises(TagNotFoundError) as exc_info,
    ):
        await remove_tag("tag-1", "db-session")

    assert exc_info.value.tag_id == "tag-1"
    mock_delete.assert_not_awaited()


def make_distribution_item(
    tag_id: str,
    title: str,
    count: int,
    category_id: str = "cat-1",
    category_name: str = "Sports",
) -> TagDistributionItem:
    return TagDistributionItem(
        tag_id=tag_id,
        tag_title=title,
        category_id=category_id,
        category_name=category_name,
        count=count,
    )


async def test_get_tagging_health_defaults_to_last_30_days_when_dates_omitted():
    distribution = [make_distribution_item("tag-1", "Football", 3)]
    with (
        patch(
            "api.services.tags.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ) as mock_select,
        patch(
            "api.services.tags.count_news_entries_by_classification_status",
            AsyncMock(return_value=2),
        ) as mock_count,
    ):
        (
            resolved_start,
            resolved_end,
            result,
            uncategorized_count,
        ) = await get_tagging_health(None, None, "db-session")

    today = date.today()
    assert resolved_end == today
    assert resolved_start == today - timedelta(days=30)
    # The single tag is the whole 3-entry total, so its own share is 100%.
    assert result == [distribution[0].model_copy(update={"tag_percentage": 100.0})]
    assert uncategorized_count == 2
    called_start, called_end, called_db = mock_select.call_args.args
    assert called_start == datetime.combine(
        resolved_start, datetime.min.time(), tzinfo=UTC
    )
    assert called_end == datetime.combine(resolved_end, datetime.max.time(), tzinfo=UTC)
    assert called_db == "db-session"
    mock_count.assert_awaited_once_with(
        ClassificationStatus.UNCATEGORIZED, called_start, called_end, "db-session"
    )


async def test_get_tagging_health_uses_explicit_dates_when_given():
    distribution = [make_distribution_item("tag-1", "Football", 1)]
    explicit_start = date(2026, 1, 1)
    explicit_end = date(2026, 1, 31)
    with (
        patch(
            "api.services.tags.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.services.tags.count_news_entries_by_classification_status",
            AsyncMock(return_value=0),
        ),
    ):
        (
            resolved_start,
            resolved_end,
            result,
            uncategorized_count,
        ) = await get_tagging_health(explicit_start, explicit_end, "db-session")

    assert resolved_start == explicit_start
    assert resolved_end == explicit_end
    # The single tag is the whole 1-entry total, so its own share is 100%.
    assert result == [distribution[0].model_copy(update={"tag_percentage": 100.0})]
    assert uncategorized_count == 0


async def test_get_tagging_health_raises_when_start_after_end():
    with pytest.raises(InvalidDateRangeError) as exc_info:
        await get_tagging_health(date(2026, 2, 1), date(2026, 1, 1), "db-session")

    assert exc_info.value.start_date == date(2026, 2, 1)
    assert exc_info.value.end_date == date(2026, 1, 1)


async def test_get_tagging_health_forwards_sort_params_to_select_tag_distribution():
    distribution = [make_distribution_item("tag-1", "Football", 3)]
    with (
        patch(
            "api.services.tags.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ) as mock_select,
        patch(
            "api.services.tags.count_news_entries_by_classification_status",
            AsyncMock(return_value=0),
        ),
    ):
        await get_tagging_health(
            None, None, "db-session", sort_by="count", sort_dir="desc"
        )

    assert mock_select.call_args.kwargs == {"sort_by": "count", "sort_dir": "desc"}


async def test_get_tagging_health_defaults_sort_params_when_omitted():
    distribution = [make_distribution_item("tag-1", "Football", 3)]
    with (
        patch(
            "api.services.tags.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ) as mock_select,
        patch(
            "api.services.tags.count_news_entries_by_classification_status",
            AsyncMock(return_value=0),
        ),
    ):
        await get_tagging_health(None, None, "db-session")

    assert mock_select.call_args.kwargs == {"sort_by": None, "sort_dir": "asc"}


async def test_get_tagging_health_computes_each_tags_own_share_of_the_total():
    """`tag_percentage` is each tag's own count as a share of the grand
    total -- not its category's combined share. Two tags in the same
    category with different counts must get different percentages (this
    is what distinguishes it from the earlier category-aggregate design:
    a 0-count tag in an active category no longer inherits that category's
    non-zero percentage, which read as nonsensical)."""
    distribution = [
        make_distribution_item("tag-1", "Football", 10, "cat-1", "Sports"),
        make_distribution_item("tag-2", "Basketball", 20, "cat-1", "Sports"),
        make_distribution_item("tag-3", "Elections", 70, "cat-2", "Politics"),
    ]
    with (
        patch(
            "api.services.tags.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.services.tags.count_news_entries_by_classification_status",
            AsyncMock(return_value=0),
        ),
    ):
        (_, _, result, _) = await get_tagging_health(None, None, "db-session")

    percentages_by_tag_id = {item.tag_id: item.tag_percentage for item in result}
    assert percentages_by_tag_id["tag-1"] == 10.0
    assert percentages_by_tag_id["tag-2"] == 20.0
    assert percentages_by_tag_id["tag-3"] == 70.0


async def test_get_tagging_health_zero_count_tag_gets_zero_percent_in_active_category():
    distribution = [
        make_distribution_item("tag-1", "Football", 0, "cat-1", "Sports"),
        make_distribution_item("tag-2", "Basketball", 20, "cat-1", "Sports"),
    ]
    with (
        patch(
            "api.services.tags.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.services.tags.count_news_entries_by_classification_status",
            AsyncMock(return_value=0),
        ),
    ):
        (_, _, result, _) = await get_tagging_health(None, None, "db-session")

    percentages_by_tag_id = {item.tag_id: item.tag_percentage for item in result}
    assert percentages_by_tag_id["tag-1"] == 0.0
    assert percentages_by_tag_id["tag-2"] == 100.0


async def test_get_tagging_health_rounds_tag_percentage_to_one_decimal():
    distribution = [
        make_distribution_item("tag-1", "Football", 1, "cat-1", "Sports"),
        make_distribution_item("tag-2", "Elections", 2, "cat-2", "Politics"),
    ]
    with (
        patch(
            "api.services.tags.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.services.tags.count_news_entries_by_classification_status",
            AsyncMock(return_value=0),
        ),
    ):
        (_, _, result, _) = await get_tagging_health(None, None, "db-session")

    percentages_by_tag_id = {item.tag_id: item.tag_percentage for item in result}
    # 1 / 3 * 100 = 33.333... -> rounded to 33.3.
    assert percentages_by_tag_id["tag-1"] == 33.3
    # 2 / 3 * 100 = 66.666... -> rounded to 66.7.
    assert percentages_by_tag_id["tag-2"] == 66.7


async def test_get_tagging_health_sets_zero_percentage_when_total_is_zero():
    distribution = [make_distribution_item("tag-1", "Football", 0)]
    with (
        patch(
            "api.services.tags.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.services.tags.count_news_entries_by_classification_status",
            AsyncMock(return_value=0),
        ),
    ):
        (_, _, result, _) = await get_tagging_health(None, None, "db-session")

    assert result[0].tag_percentage == 0.0


async def test_get_tagging_health_does_not_forward_tag_percentage_sort_to_crud():
    """`select_tag_distribution` has no idea what `tag_percentage` is --
    it's computed afterward, from the full distribution. So when the
    caller asks to sort by it, `get_tagging_health` must fetch the default
    (category/tag alphabetical) order from the CRUD layer and do the
    percentage sort itself in Python."""
    distribution = [make_distribution_item("tag-1", "Football", 3)]
    with (
        patch(
            "api.services.tags.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ) as mock_select,
        patch(
            "api.services.tags.count_news_entries_by_classification_status",
            AsyncMock(return_value=0),
        ),
    ):
        await get_tagging_health(
            None, None, "db-session", sort_by="tag_percentage", sort_dir="desc"
        )

    assert mock_select.call_args.kwargs == {"sort_by": None, "sort_dir": "desc"}


async def test_get_tagging_health_sorts_by_tag_percentage_descending():
    distribution = [
        make_distribution_item("tag-1", "Football", 10, "cat-1", "Sports"),
        make_distribution_item("tag-2", "Basketball", 20, "cat-1", "Sports"),
        make_distribution_item("tag-3", "Elections", 70, "cat-2", "Politics"),
    ]
    with (
        patch(
            "api.services.tags.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.services.tags.count_news_entries_by_classification_status",
            AsyncMock(return_value=0),
        ),
    ):
        (_, _, result, _) = await get_tagging_health(
            None, None, "db-session", sort_by="tag_percentage", sort_dir="desc"
        )

    assert [item.tag_title for item in result] == [
        "Elections",
        "Basketball",
        "Football",
    ]


async def test_get_tagging_health_sorts_by_tag_percentage_ascending():
    distribution = [
        make_distribution_item("tag-1", "Football", 10, "cat-1", "Sports"),
        make_distribution_item("tag-2", "Basketball", 20, "cat-1", "Sports"),
        make_distribution_item("tag-3", "Elections", 70, "cat-2", "Politics"),
    ]
    with (
        patch(
            "api.services.tags.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.services.tags.count_news_entries_by_classification_status",
            AsyncMock(return_value=0),
        ),
    ):
        (_, _, result, _) = await get_tagging_health(
            None, None, "db-session", sort_by="tag_percentage", sort_dir="asc"
        )

    assert [item.tag_title for item in result] == [
        "Football",
        "Basketball",
        "Elections",
    ]
