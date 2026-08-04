"""Application version, stamped into the image at deploy time by CI."""

from functools import lru_cache
from pathlib import Path

_VERSION_FILE = Path(__file__).resolve().parent.parent / "VERSION"
_DEV_VERSION = "0.0.0-dev"


@lru_cache
def get_app_version() -> str:
    """Return the semantic version stamped into this build.

    Falls back to a dev marker when no VERSION file is present, e.g. when
    running locally via docker-compose, where nothing stamps this file.
    """
    try:
        return _VERSION_FILE.read_text().strip() or _DEV_VERSION
    except FileNotFoundError:
        return _DEV_VERSION
