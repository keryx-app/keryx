"""Unit tests for api/services/pubsub_tokens.py -- pure, no I/O.

This exact algorithm is duplicated in pubsub/app/tokens.py (a separately
deployed service with its own dependencies) so the two sides can verify
each other's tokens without sharing a Python package -- see that module's
own test file, tests/unit/test_tokens.py under pubsub/, for the identical
suite run against pubsub's copy.
"""

import pytest

from api.services.pubsub_tokens import InvalidTokenError, create_token, verify_token

_SECRET = "test-secret"


def test_verify_token_round_trips_the_channel():
    token = create_token("user:123:summaries", _SECRET, ttl_seconds=60)

    channel = verify_token(token, _SECRET)

    assert channel == "user:123:summaries"


def test_verify_token_rejects_a_tampered_signature():
    token = create_token("user:123:summaries", _SECRET, ttl_seconds=60)
    payload_b64, _signature = token.split(".", 1)
    tampered = f"{payload_b64}.{'0' * 64}"

    with pytest.raises(InvalidTokenError):
        verify_token(tampered, _SECRET)


def test_verify_token_rejects_the_wrong_secret():
    token = create_token("user:123:summaries", _SECRET, ttl_seconds=60)

    with pytest.raises(InvalidTokenError):
        verify_token(token, "a-different-secret")


def test_verify_token_rejects_an_expired_token():
    token = create_token("user:123:summaries", _SECRET, ttl_seconds=-1)

    with pytest.raises(InvalidTokenError):
        verify_token(token, _SECRET)


def test_verify_token_rejects_a_malformed_token_with_no_separator():
    with pytest.raises(InvalidTokenError):
        verify_token("not-a-real-token", _SECRET)


def test_verify_token_rejects_a_malformed_payload():
    with pytest.raises(InvalidTokenError):
        verify_token("not-valid-base64!!!.somesignature", _SECRET)
