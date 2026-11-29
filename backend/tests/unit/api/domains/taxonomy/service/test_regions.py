"""Unit tests for the region catalog service
(api/domains/taxonomy/service/regions.py).

The crud (data-access) layer is mocked throughout since the behavior under
test is the service's own validation branching, not the database.
"""

from unittest.mock import AsyncMock, patch

import pytest

from api.domains.taxonomy.service.regions import (
    DuplicateRegionNameError,
    RegionParentNotFoundError,
    list_regions,
    register_region,
)
from api.domains.taxonomy.types import RegionItem
from infrastructure.models.news import RegionKind


def make_region(
    id_: str, name: str, kind: RegionKind, parent_id: str | None = None
) -> RegionItem:
    return RegionItem(id=id_, name=name, kind=kind, parent_id=parent_id)


async def test_list_regions_returns_every_region():
    regions = [make_region("r-1", "Europe", RegionKind.AREA)]
    with patch(
        "api.domains.taxonomy.service.regions.select_regions",
        AsyncMock(return_value=regions),
    ) as mock_select:
        result = await list_regions("db-session")

    assert result == regions
    mock_select.assert_awaited_once_with("db-session")


async def test_register_region_creates_a_top_level_region():
    created = make_region("r-1", "Europe", RegionKind.AREA)
    with (
        patch(
            "api.domains.taxonomy.service.regions.select_region_by_name",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.domains.taxonomy.service.regions.insert_region",
            AsyncMock(return_value=created),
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
            "api.domains.taxonomy.service.regions.select_region_by_id",
            AsyncMock(return_value=parent),
        ) as mock_select_parent,
        patch(
            "api.domains.taxonomy.service.regions.select_region_by_name",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.domains.taxonomy.service.regions.insert_region",
            AsyncMock(return_value=created),
        ),
    ):
        result = await register_region(
            "France", RegionKind.COUNTRY, "r-1", "db-session"
        )

    assert result == created
    mock_select_parent.assert_awaited_once_with("r-1", "db-session")


async def test_register_region_raises_when_parent_not_found():
    with (
        patch(
            "api.domains.taxonomy.service.regions.select_region_by_id",
            AsyncMock(return_value=None),
        ),
        pytest.raises(RegionParentNotFoundError),
    ):
        await register_region("France", RegionKind.COUNTRY, "missing-id", "db-session")


async def test_register_region_raises_when_name_already_exists():
    existing = make_region("r-1", "Europe", RegionKind.AREA)
    with (
        patch(
            "api.domains.taxonomy.service.regions.select_region_by_name",
            AsyncMock(return_value=existing),
        ),
        pytest.raises(DuplicateRegionNameError),
    ):
        await register_region("Europe", RegionKind.AREA, None, "db-session")
