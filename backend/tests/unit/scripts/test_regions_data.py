"""Pins the shape of the seeded region catalog (scripts/data/regions.json).

Regions are independent (KER-149): countries and alliances carry
preferences and tags, areas only group countries, and alliance membership
lives in each alliance's `members` list -- never in a country's `parent`.
"""

import json
from pathlib import Path

REGIONS_FILE = Path(__file__).resolve().parents[3] / "scripts" / "data" / "regions.json"


def _load_regions() -> list[dict]:
    with REGIONS_FILE.open() as f:
        return json.load(f)


def _regions_by_name() -> dict[str, dict]:
    return {region["name"]: region for region in _load_regions()}


def _of_kind(kind: str) -> list[dict]:
    return [region for region in _load_regions() if region["kind"] == kind]


def test_only_countries_alliances_and_areas_exist():
    assert {region["kind"] for region in _load_regions()} == {
        "country",
        "alliance",
        "area",
    }


def test_there_are_six_areas_and_no_global_or_nordics():
    regions = _regions_by_name()

    assert {area["name"] for area in _of_kind("area")} == {
        "Europe",
        "Middle East",
        "Asia Pacific",
        "Africa",
        "Latin America",
        "North America",
    }
    assert "Global" not in regions
    assert "Nordics" not in regions


def test_every_country_sits_directly_under_an_area():
    areas = {area["name"] for area in _of_kind("area")}

    for country in _of_kind("country"):
        assert country["parent"] in areas, country["name"]


def test_areas_and_alliances_have_no_parent():
    for region in _of_kind("area") + _of_kind("alliance"):
        assert region["parent"] is None, region["name"]


def test_alliances_are_eu_and_nato_with_their_members():
    alliances = {alliance["name"]: alliance for alliance in _of_kind("alliance")}

    assert set(alliances) == {"EU", "NATO"}
    assert len(alliances["EU"]["members"]) == 27
    assert len(alliances["NATO"]["members"]) == 32
    # Membership overlaps freely: a country can be in several alliances.
    assert {"Denmark", "Sweden", "Finland"} <= set(alliances["EU"]["members"])
    assert {"Denmark", "Norway", "United States"} <= set(alliances["NATO"]["members"])


def test_every_alliance_member_is_a_known_country():
    countries = {country["name"] for country in _of_kind("country")}

    for alliance in _of_kind("alliance"):
        assert set(alliance["members"]) <= countries, alliance["name"]


def test_every_parent_is_listed_before_its_children():
    """seed_regions resolves `parent` by name against regions already seen
    and raises otherwise, so the file must stay topologically ordered."""
    seen: set[str] = set()
    for region in _load_regions():
        assert region["parent"] is None or region["parent"] in seen, region["name"]
        seen.add(region["name"])
