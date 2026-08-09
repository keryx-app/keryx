"""Unit tests for the shared Inngest client (api/inngest/client.py)."""

import inngest

from api.inngest.client import get_inngest_client
from api.settings import get_inngest_settings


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
