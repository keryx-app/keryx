"""Pins the shape of the seeded region catalog (scripts/data/regions.json).

The scoring formula inherits a region preference down the `parent` chain,
so a wrong parent here silently changes whose preferences reach which
articles (KER-148: Denmark/Sweden/Finland sat under Nordics, so an EU
preference never reached them).
"""

import json
from pathlib import Path

REGIONS_FILE = Path(__file__).resolve().parents[3] / "scripts" / "data" / "regions.json"


def _load_regions() -> list[dict]:
    with REGIONS_FILE.open() as f:
        return json.load(f)


def _regions_by_name() -> dict[str, dict]:
    return {region["name"]: region for region in _load_regions()}


def _children_of(parent: str) -> set[str]:
    return {region["name"] for region in _load_regions() if region["parent"] == parent}


def test_eu_has_all_27_member_states():
    members = _children_of("EU")

    assert len(members) == 27
    assert {"Denmark", "Sweden", "Finland"} <= members


def test_nordics_is_a_bloc_under_europe_with_no_children():
    nordics = _regions_by_name()["Nordics"]

    assert nordics["kind"] == "bloc"
    assert nordics["parent"] == "Europe"
    assert _children_of("Nordics") == set()


def test_non_eu_nordic_countries_sit_directly_under_europe():
    regions = _regions_by_name()

    for name in ("Norway", "Iceland", "Greenland"):
        assert regions[name]["parent"] == "Europe", name


def test_there_are_six_broad_regions():
    broad_regions = {
        region["name"] for region in _load_regions() if region["kind"] == "broad_region"
    }

    assert broad_regions == {
        "Europe",
        "Middle East",
        "Asia Pacific",
        "Africa",
        "Latin America",
        "North America",
    }


def test_every_parent_is_listed_before_its_children():
    """seed_regions resolves `parent` by name against regions already seen
    and raises otherwise, so the file must stay topologically ordered."""
    seen: set[str] = set()
    for region in _load_regions():
        assert region["parent"] is None or region["parent"] in seen, region["name"]
        seen.add(region["name"])
