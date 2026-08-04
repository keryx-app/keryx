"""Unit tests for `get_app_version` (api/version.py)."""

from pathlib import Path
from unittest.mock import patch

from api.version import get_app_version


def test_get_app_version_returns_stamped_version_when_file_present(tmp_path: Path):
    version_file = tmp_path / "VERSION"
    version_file.write_text("1.2.3\n")

    get_app_version.cache_clear()
    with patch("api.version._VERSION_FILE", version_file):
        assert get_app_version() == "1.2.3"
    get_app_version.cache_clear()


def test_get_app_version_falls_back_to_dev_marker_when_file_missing(tmp_path: Path):
    missing_file = tmp_path / "VERSION"

    get_app_version.cache_clear()
    with patch("api.version._VERSION_FILE", missing_file):
        assert get_app_version() == "0.0.0-dev"
    get_app_version.cache_clear()


def test_get_app_version_falls_back_to_dev_marker_when_file_empty(tmp_path: Path):
    version_file = tmp_path / "VERSION"
    version_file.write_text("   \n")

    get_app_version.cache_clear()
    with patch("api.version._VERSION_FILE", version_file):
        assert get_app_version() == "0.0.0-dev"
    get_app_version.cache_clear()
