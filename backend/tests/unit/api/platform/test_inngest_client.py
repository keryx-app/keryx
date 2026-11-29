"""Unit tests for the shared Inngest client (api/platform/inngest_client.py)."""

import inngest

from api.platform.inngest_client import get_inngest_client
from api.platform.settings import get_inngest_settings


def test_get_inngest_client_uses_the_keryx_app_id():
    get_inngest_settings.cache_clear()
    get_inngest_client.cache_clear()

    client = get_inngest_client()

    assert isinstance(client, inngest.Inngest)
    assert client.app_id == "keryx"


def test_get_inngest_client_is_cached():
    get_inngest_settings.cache_clear()
    get_inngest_client.cache_clear()

    assert get_inngest_client() is get_inngest_client()


def test_get_inngest_client_treats_empty_signing_key_as_dev_mode(monkeypatch):
    """docker-compose passes `INNGEST_SIGNING_KEY=${INNGEST_SIGNING_KEY:-}`,
    which sets the env var to an empty string (not unset) when no key is
    configured -- this must still resolve to dev mode, not Cloud mode."""
    monkeypatch.setenv("INNGEST_SIGNING_KEY", "")
    get_inngest_settings.cache_clear()
    get_inngest_client.cache_clear()

    client = get_inngest_client()

    assert client.is_production is False


def test_get_inngest_client_treats_real_signing_key_as_production_mode(monkeypatch):
    monkeypatch.setenv("INNGEST_SIGNING_KEY", "signkey-real")
    get_inngest_settings.cache_clear()
    get_inngest_client.cache_clear()

    client = get_inngest_client()

    assert client.is_production is True


def test_get_inngest_client_uses_dev_server_url_for_api_origins_when_configured(
    monkeypatch,
):
    """The SDK's own dev-mode default origin, http://127.0.0.1:8288, only
    resolves when both the app and the Dev Server run directly on the host.
    Inside docker-compose, where the Dev Server runs in its own container,
    the app must be told the Dev Server's actual reachable address."""
    monkeypatch.delenv("INNGEST_SIGNING_KEY", raising=False)
    monkeypatch.setenv("INNGEST_DEV_SERVER_URL", "http://inngest:8288")
    get_inngest_settings.cache_clear()
    get_inngest_client.cache_clear()

    client = get_inngest_client()

    assert client.api_origin.startswith("http://inngest:8288")
    assert client.event_api_origin.startswith("http://inngest:8288")


def test_get_inngest_client_ignores_dev_server_url_in_production_mode(monkeypatch):
    monkeypatch.setenv("INNGEST_SIGNING_KEY", "signkey-real")
    monkeypatch.setenv("INNGEST_DEV_SERVER_URL", "http://inngest:8288")
    get_inngest_settings.cache_clear()
    get_inngest_client.cache_clear()

    client = get_inngest_client()

    assert "inngest:8288" not in client.api_origin
    assert "inngest:8288" not in client.event_api_origin


def test_get_inngest_client_treats_empty_event_key_as_unset(monkeypatch):
    """docker-compose passes `INNGEST_EVENT_KEY=${INNGEST_EVENT_KEY:-}`,
    which sets the env var to an empty string (not unset) when no key is
    configured. Passing that empty string straight through as `event_key=""`
    short-circuits the SDK's own "no key configured -> use the dummy dev
    key" fallback (which checks `is not None`, not truthiness), producing a
    malformed send request instead of a working dev-mode one."""
    monkeypatch.setenv("INNGEST_EVENT_KEY", "")
    get_inngest_settings.cache_clear()
    get_inngest_client.cache_clear()

    client = get_inngest_client()

    assert client.event_key is None


def test_get_inngest_client_treats_empty_signing_key_as_unset(monkeypatch):
    monkeypatch.setenv("INNGEST_SIGNING_KEY", "")
    get_inngest_settings.cache_clear()
    get_inngest_client.cache_clear()

    client = get_inngest_client()

    assert client.signing_key is None
