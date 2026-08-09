"""Unit tests for the shared Inngest client (api/inngest/client.py)."""

import inngest

from api.inngest.client import get_inngest_client


def test_get_inngest_client_uses_the_keryx_app_id():
    client = get_inngest_client()

    assert isinstance(client, inngest.Inngest)
    assert client.app_id == "keryx"


def test_get_inngest_client_is_cached():
    assert get_inngest_client() is get_inngest_client()
