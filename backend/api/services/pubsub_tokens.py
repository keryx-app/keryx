"""HMAC-signed pubsub subscribe tokens. Stdlib-only (no JWT dependency) --
a token is `{base64url(json payload)}.{hex hmac-sha256 signature}`. This
exact algorithm is duplicated in pubsub/app/tokens.py: the two are
separately deployed services with no shared package, so they interoperate
only by both implementing the same bytes-in, bytes-out scheme. Keep the two
copies identical if either ever changes.
"""

import base64
import hashlib
import hmac
import json
import time


class InvalidTokenError(ValueError):
    """Raised by verify_token for a malformed, tampered, or expired token."""


def create_token(channel: str, secret: str, ttl_seconds: int) -> str:
    payload = {"channel": channel, "exp": int(time.time()) + ttl_seconds}
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode(
        "utf-8"
    )
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).rstrip(b"=").decode("ascii")
    signature = hmac.new(
        secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256
    ).hexdigest()
    return f"{payload_b64}.{signature}"


def verify_token(token: str, secret: str) -> str:
    """Returns the token's channel if it is validly signed and unexpired;
    raises InvalidTokenError otherwise."""
    try:
        payload_b64, signature = token.split(".", 1)
    except ValueError:
        raise InvalidTokenError("Malformed token") from None

    expected_signature = hmac.new(
        secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(signature, expected_signature):
        raise InvalidTokenError("Invalid signature")

    padding = "=" * (-len(payload_b64) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(payload_b64 + padding))
    except (ValueError, UnicodeDecodeError):
        raise InvalidTokenError("Malformed payload") from None

    if payload.get("exp", 0) < time.time():
        raise InvalidTokenError("Token expired")

    channel = payload.get("channel")
    if not isinstance(channel, str):
        raise InvalidTokenError("Missing channel")
    return channel
