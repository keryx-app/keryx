"""Unit tests for the region catalog service functions
(api/services/regions.py).

The crud (data-access) layer is mocked throughout since the behavior under
test is the service's own validation branching, not the database.
"""

from unittest.mock import AsyncMock, patch

import pytest

from api.crud.regions import RegionItem
from api.services.regions import (
    DuplicateRegionIdsError,
    DuplicateRegionNameError,
    RegionParentNotFoundError,
    UnknownRegionsError,
    list_region_preferences,
    list_regions,
    register_region,
    set_region_preferences,
)
from infrastructure.models.news import RegionKind
from infrastructure.models.user import RegionPreference


def make_region(
    id_: str, name: str, kind: RegionKind, parent_id: str | None = None
) -> RegionItem:
    return RegionItem(id=id_, name=name, kind=kind, parent_id=parent_id)


async def test_list_regions_returns_every_region():
    regions = [make_region("r-1", "Europe", RegionKind.AREA)]
    with patch(
        "api.services.regions.select_regions", AsyncMock(return_value=regions)
    ) as mock_select:
        result = await list_regions("db-session")

    assert result == regions
    mock_select.assert_awaited_once_with("db-session")


async def test_register_region_creates_a_top_level_region():
    created = make_region("r-1", "Europe", RegionKind.AREA)
    with (
        patch(
            "api.services.regions.select_region_by_name", AsyncMock(return_value=None)
        ),
        patch(
            "api.services.regions.insert_region", AsyncMock(return_value=created)
        ) as mock_insert,
    ):
        result = await register_region("Europe", RegionKind.AREA, None, "db-session")

    assert result == created
    mock_insert.assert_awaited_once_with("Europe", RegionKind.AREA, None, "db-session")


async def test_register_region_validates_parent_exists():
    parent = make_region("r-1", "Europe", RegionKind.AREA)
    created = make_region("r-2", "France", RegionKind.COUNTRY, parent_id="r-1")
    with (
        patch(
            "api.services.regions.select_region_by_id", AsyncMock(return_value=parent)
        ) as mock_select_parent,
        patch(
            "api.services.regions.select_region_by_name", AsyncMock(return_value=None)
        ),
        patch("api.services.regions.insert_region", AsyncMock(return_value=created)),
    ):
        result = await register_region(
            "France", RegionKind.COUNTRY, "r-1", "db-session"
        )

    assert result == created
    mock_select_parent.assert_awaited_once_with("r-1", "db-session")


async def test_register_region_raises_when_parent_not_found():
    with (
        patch("api.services.regions.select_region_by_id", AsyncMock(return_value=None)),
        pytest.raises(RegionParentNotFoundError),
    ):
        await register_region("France", RegionKind.COUNTRY, "missing-id", "db-session")


async def test_register_region_raises_when_name_already_exists():
    existing = make_region("r-1", "Europe", RegionKind.AREA)
    with (
        patch(
            "api.services.regions.select_region_by_name",
            AsyncMock(return_value=existing),
        ),
        pytest.raises(DuplicateRegionNameError),
    ):
        await register_region("Europe", RegionKind.AREA, None, "db-session")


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


async def test_list_region_preferences_marks_an_explicit_normal_row_as_explicit():
    """An explicit Normal row opts a region out of its ancestor's setting in
    scoring, but resolves to the same `normal` preference as an absent row --
    `explicit` is the only signal that tells them apart."""
    regions = [make_region("r-1", "France", RegionKind.COUNTRY)]
    with (
        patch("api.services.regions.select_regions", AsyncMock(return_value=regions)),
        patch(
            "api.services.regions.select_region_preferences",
            AsyncMock(return_value={"r-1": RegionPreference.NORMAL}),
        ),
    ):
        result = await list_region_preferences("user-id", "db-session")

    assert result[0].preference == RegionPreference.NORMAL
    assert result[0].explicit is True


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
        patch("api.services.regions.refresh_feed_cache_for_user", AsyncMock()),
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
    assert {item.id: (item.preference, item.explicit) for item in result} == {
        "r-1": (RegionPreference.FEWER, True),
        "r-2": (RegionPreference.NORMAL, False),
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
        patch("api.services.regions.refresh_feed_cache_for_user", AsyncMock()),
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
            "api.services.regions.refresh_feed_cache_for_user", AsyncMock()
        ) as refresh_mock,
    ):
        await set_region_preferences("user-id", [("r-1", RegionPreference.FEWER)], "db")

    refresh_mock.assert_awaited_once_with("user-id", "db")
