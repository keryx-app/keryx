"""Shared Inngest client.

A single `Inngest` client is used both to send events (from
`api.domains.ranking.service.feed`, Task 6) and to serve/execute functions (from
`api.inngest.functions` via `api.routers.inngest`, Task 5), so it lives in
its own module both of those can import without creating a circular import
between them.
"""

import os
from functools import lru_cache

import inngest

from api.platform.settings import get_inngest_settings

_EMPTY_STRING_ENV_KEYS = ("INNGEST_EVENT_KEY", "INNGEST_SIGNING_KEY")


def _clear_empty_string_env_vars() -> None:
    """docker-compose sets these via `${VAR:-}`, which -- when a developer
    hasn't set a real value -- produces an empty string, not an unset
    variable. That alone would be harmless if we only read settings through
    `get_inngest_settings()`, but the Inngest SDK's own constructor falls
    back to `os.getenv(...)` directly whenever the value we pass it is
    falsy (`signing_key or os.getenv(...)`), which re-reads the raw empty
    string straight out of the process environment regardless of what we
    pass. So `os.environ` itself has to have these genuinely absent, not
    just falsy, for the SDK's "no key configured" fallback (dev mode,
    dummy event key) to actually engage.
    """
    for key in _EMPTY_STRING_ENV_KEYS:
        if os.environ.get(key) == "":
            del os.environ[key]


@lru_cache
def get_inngest_client() -> inngest.Inngest:
    """Get the cached Inngest client instance.

    `is_production` is derived from whether a signing key is configured,
    rather than left to the SDK's own default (Cloud mode) -- without this,
    serving functions locally or in tests fails fast with
    `SigningKeyMissingError` the moment `inngest.fast_api.serve` is called.

    In dev mode, `api_base_url`/`event_api_base_url` are set from
    `INNGEST_DEV_SERVER_URL` when configured -- the SDK's own dev-mode
    default (`http://127.0.0.1:8288`) only resolves when both the app and
    the Dev Server run directly on the host. Inside docker-compose, where
    the Dev Server runs in its own container, the app needs to be told its
    actual reachable address (e.g. `http://inngest:8288`, the compose
    service name) or every registration/event-send call fails to connect.
    Left `None` in production, so the SDK's real Cloud origins are used.
    """
    _clear_empty_string_env_vars()
    settings = get_inngest_settings()
    event_key = settings.inngest_event_key or None
    signing_key = settings.inngest_signing_key or None
    is_production = bool(signing_key)
    dev_server_url = None if is_production else settings.inngest_dev_server_url
    return inngest.Inngest(
        app_id=settings.inngest_app_id,
        event_key=event_key,
        signing_key=signing_key,
        is_production=is_production,
        api_base_url=dev_server_url,
        event_api_base_url=dev_server_url,
    )
