"""Unit tests for the legacy region-preference service
(api/services/regions.py), with the crud layer mocked.
"""

from unittest.mock import AsyncMock, patch

import pytest

from api.domains.taxonomy.types import RegionItem
from api.services.regions import (
    DuplicateRegionIdsError,
    UnknownRegionsError,
    list_region_preferences,
    set_region_preferences,
)
from infrastructure.models.news import RegionKind
from infrastructure.models.user import RegionPreference


def make_region(
    id_: str, name: str, kind: RegionKind, parent_id: str | None = None
) -> RegionItem:
    return RegionItem(id=id_, name=name, kind=kind, parent_id=parent_id)


async def test_list_region_preferences_lists_every_region_with_areas_at_normal():
    """Areas stay in the list so the UI can group countries under them,
    but never carry a preference of their own."""
    regions = [
        make_region("r-1", "France", RegionKind.COUNTRY, parent_id="r-3"),
        make_region("r-2", "EU", RegionKind.ALLIANCE),
        make_region("r-3", "Europe", RegionKind.AREA),
    ]
    with (
        patch("api.services.regions.select_regions", AsyncMock(return_value=regions)),
        patch(
            "api.services.regions.select_region_preferences",
            AsyncMock(return_value={"r-1": RegionPreference.PRIORITY}),
        ),
    ):
        result = await list_region_preferences("user-id", "db-session")

    assert {item.id: item.preference for item in result} == {
        "r-1": RegionPreference.PRIORITY,
        "r-2": RegionPreference.NORMAL,
        "r-3": RegionPreference.NORMAL,
    }


async def test_set_region_preferences_persists_and_returns_full_list():
    regions = [
        make_region("r-1", "France", RegionKind.COUNTRY),
        make_region("r-2", "Germany", RegionKind.COUNTRY),
    ]
    with (
        patch("api.services.regions.select_regions", AsyncMock(return_value=regions)),
        patch(
            "api.services.regions.replace_region_preferences", AsyncMock()
        ) as mock_replace,
        patch(
            "api.services.regions.select_region_preferences",
            AsyncMock(return_value={"r-1": RegionPreference.FEWER}),
        ),
        patch("api.services.regions.refresh_after_settings_change", AsyncMock()),
    ):
        result = await set_region_preferences(
            "user-id",
            [("r-1", RegionPreference.FEWER), ("r-2", RegionPreference.NORMAL)],
            "db",
        )

    mock_replace.assert_awaited_once_with(
        "user-id",
        {"r-1": RegionPreference.FEWER, "r-2": RegionPreference.NORMAL},
        "db",
    )
    assert {item.id: item.preference for item in result} == {
        "r-1": RegionPreference.FEWER,
        "r-2": RegionPreference.NORMAL,
    }


async def test_set_region_preferences_raises_on_unknown_region_id():
    regions = [make_region("r-1", "France", RegionKind.COUNTRY)]
    with (
        patch("api.services.regions.select_regions", AsyncMock(return_value=regions)),
        patch(
            "api.services.regions.replace_region_preferences", AsyncMock()
        ) as mock_replace,
        pytest.raises(UnknownRegionsError) as exc,
    ):
        await set_region_preferences(
            "user-id", [("does-not-exist", RegionPreference.FEWER)], "db"
        )

    assert exc.value.unknown_ids == {"does-not-exist"}
    mock_replace.assert_not_awaited()


async def test_set_region_preferences_treats_an_area_as_unknown():
    regions = [make_region("r-1", "Europe", RegionKind.AREA)]
    with (
        patch("api.services.regions.select_regions", AsyncMock(return_value=regions)),
        patch(
            "api.services.regions.replace_region_preferences", AsyncMock()
        ) as mock_replace,
        pytest.raises(UnknownRegionsError) as exc,
    ):
        await set_region_preferences(
            "user-id", [("r-1", RegionPreference.PRIORITY)], "db"
        )

    assert exc.value.unknown_ids == {"r-1"}
    mock_replace.assert_not_awaited()


async def test_set_region_preferences_raises_on_duplicate_region_id():
    regions = [make_region("r-1", "France", RegionKind.COUNTRY)]
    with (
        patch("api.services.regions.select_regions", AsyncMock(return_value=regions)),
        patch(
            "api.services.regions.replace_region_preferences", AsyncMock()
        ) as mock_replace,
        pytest.raises(DuplicateRegionIdsError) as exc,
    ):
        await set_region_preferences(
            "user-id",
            [("r-1", RegionPreference.FEWER), ("r-1", RegionPreference.PRIORITY)],
            "db",
        )

    assert exc.value.duplicate_ids == {"r-1"}
    mock_replace.assert_not_awaited()


async def test_set_region_preferences_empty_request_clears_everything():
    with (
        patch("api.services.regions.select_regions", AsyncMock(return_value=[])),
        patch(
            "api.services.regions.replace_region_preferences", AsyncMock()
        ) as mock_replace,
        patch(
            "api.services.regions.select_region_preferences",
            AsyncMock(return_value={}),
        ),
        patch("api.services.regions.refresh_after_settings_change", AsyncMock()),
    ):
        result = await set_region_preferences("user-id", [], "db")

    assert result == []
    mock_replace.assert_awaited_once_with("user-id", {}, "db")


async def test_set_region_preferences_refreshes_the_feed_cache():
    regions = [make_region("r-1", "France", RegionKind.COUNTRY)]
    with (
        patch("api.services.regions.select_regions", AsyncMock(return_value=regions)),
        patch("api.services.regions.replace_region_preferences", AsyncMock()),
        patch(
            "api.services.regions.select_region_preferences",
            AsyncMock(return_value={"r-1": RegionPreference.FEWER}),
        ),
        patch(
            "api.services.regions.refresh_after_settings_change", AsyncMock()
        ) as refresh_mock,
    ):
        await set_region_preferences("user-id", [("r-1", RegionPreference.FEWER)], "db")

    refresh_mock.assert_awaited_once_with("user-id", "db")
