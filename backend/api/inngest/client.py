"""Shared Inngest client.

A single `Inngest` client is used both to send events (from
`api.services.news`, Task 6) and to serve/execute functions (from
`api.inngest.functions` via `api.routers.inngest`, Task 5), so it lives in
its own module both of those can import without creating a circular import
between them.
"""

from functools import lru_cache

import inngest
from api.settings import get_inngest_settings


@lru_cache
def get_inngest_client() -> inngest.Inngest:
    """Get the cached Inngest client instance.

    `is_production` is derived from whether a signing key is configured,
    rather than left to the SDK's own default (Cloud mode) -- without this,
    serving functions locally or in tests (where `INNGEST_SIGNING_KEY` is
    unset, matching the local Dev Server's needs) fails fast with
    `SigningKeyMissingError` the moment `inngest.fast_api.serve` is called.
    Uses `bool(...)` rather than `is not None`: docker-compose passes
    `INNGEST_SIGNING_KEY=${INNGEST_SIGNING_KEY:-}`, which sets the env var to
    an empty string (not unset) when no key is configured, and `"" is not
    None` is `True`.
    """
    settings = get_inngest_settings()
    return inngest.Inngest(
        app_id="keryx",
        event_key=settings.inngest_event_key,
        signing_key=settings.inngest_signing_key,
        is_production=bool(settings.inngest_signing_key),
    )
