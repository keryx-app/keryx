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
    """Get the cached Inngest client instance."""
    settings = get_inngest_settings()
    return inngest.Inngest(
        app_id="keryx",
        event_key=settings.inngest_event_key,
        signing_key=settings.inngest_signing_key,
    )
