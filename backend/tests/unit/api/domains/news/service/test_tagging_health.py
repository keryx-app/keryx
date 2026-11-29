"""Unit tests for the tagging-health service
(api/domains/news/service/tagging_health.py), with the crud layer mocked.
"""

from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from api.domains.news.service.tagging_health import (
    InvalidDateRangeError,
    get_tagging_health,
)
from api.domains.news.types import TagDistributionItem
from infrastructure.models.news import ClassificationStatus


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
            "api.domains.news.service.tagging_health.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ) as mock_select,
        patch(
            "api.domains.news.service.tagging_health.count_news_entries_by_classification_status",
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
            "api.domains.news.service.tagging_health.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.domains.news.service.tagging_health.count_news_entries_by_classification_status",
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
            "api.domains.news.service.tagging_health.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ) as mock_select,
        patch(
            "api.domains.news.service.tagging_health.count_news_entries_by_classification_status",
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
            "api.domains.news.service.tagging_health.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ) as mock_select,
        patch(
            "api.domains.news.service.tagging_health.count_news_entries_by_classification_status",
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
            "api.domains.news.service.tagging_health.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.domains.news.service.tagging_health.count_news_entries_by_classification_status",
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
            "api.domains.news.service.tagging_health.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.domains.news.service.tagging_health.count_news_entries_by_classification_status",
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
            "api.domains.news.service.tagging_health.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.domains.news.service.tagging_health.count_news_entries_by_classification_status",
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
            "api.domains.news.service.tagging_health.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.domains.news.service.tagging_health.count_news_entries_by_classification_status",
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
            "api.domains.news.service.tagging_health.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ) as mock_select,
        patch(
            "api.domains.news.service.tagging_health.count_news_entries_by_classification_status",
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
            "api.domains.news.service.tagging_health.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.domains.news.service.tagging_health.count_news_entries_by_classification_status",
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
            "api.domains.news.service.tagging_health.select_tag_distribution",
            AsyncMock(return_value=distribution),
        ),
        patch(
            "api.domains.news.service.tagging_health.count_news_entries_by_classification_status",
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
