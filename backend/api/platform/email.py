"""Transactional email delivery via the Resend Python SDK.

Callers get the sender from `get_email_sender()` and call `send(...)`. It is
a `ResendEmailSender`, or a `NullEmailSender` that sends nothing when
`AppSettings.enable_test_endpoints` is true. Tests swap the sender in one
place (`tests/fakes.py`).

Called from `UserManager.on_after_forgot_password` and
`on_after_request_verify` (`api/auth.py`), and by the newsletter delivery
(`api/domains/newsletters/service/delivery.py`). Uses the SDK's `send_async`,
backed by httpx (already a project dependency) -- not the SDK's default
synchronous `send`, which would block the event loop.
"""

import base64
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

import resend

from api.platform.settings import get_app_settings, get_email_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class InlineImage:
    """An image attached to an email and shown in its HTML body via
    `<img src="cid:{content_id}">`."""

    content_id: str
    filename: str
    content: bytes


class EmailSender(Protocol):
    async def send(
        self,
        to: str,
        subject: str,
        html: str,
        text: str,
        inline_images: Sequence[InlineImage] = (),
        headers: Mapping[str, str] | None = None,
        idempotency_key: str | None = None,
    ) -> str | None:
        """Sends one email and returns the provider's id for it, or `None`
        when nothing was sent."""
        ...


class ResendEmailSender:
    """Sends through Resend: an HTML body, a plain-text alternative
    (HTML-only mail scores worse with spam filters), any inline images the
    HTML references, and any extra `headers` (the newsletter's
    `List-Unsubscribe`). Raises `resend.exceptions.ResendError` on a
    Resend-side failure; the caller decides what to do about it.

    `idempotency_key` makes Resend treat a repeat send with the same key
    (within 24 h) as the same email, so a retried send never delivers
    twice."""

    async def send(
        self,
        to: str,
        subject: str,
        html: str,
        text: str,
        inline_images: Sequence[InlineImage] = (),
        headers: Mapping[str, str] | None = None,
        idempotency_key: str | None = None,
    ) -> str | None:
        settings = get_email_settings()
        resend.api_key = settings.resend_api_key
        params: resend.Emails.SendParams = {
            "from": settings.email_from_address,
            "to": [to],
            "subject": subject,
            "html": html,
            "text": text,
        }
        if inline_images:
            params["attachments"] = [
                {
                    "filename": image.filename,
                    "content": base64.b64encode(image.content).decode(),
                    "content_id": image.content_id,
                }
                for image in inline_images
            ]
        if headers:
            params["headers"] = dict(headers)
        if idempotency_key is None:
            response = await resend.Emails.send_async(params)
        else:
            response = await resend.Emails.send_async(
                params, {"idempotency_key": idempotency_key}
            )
        return response["id"]


class NullEmailSender:
    """Sends nothing, used while `AppSettings.enable_test_endpoints` is true.
    e2e drives real signup and "resend verification email" flows through the
    actual endpoints (onboarding.spec.ts, verify-email.spec.ts), which would
    otherwise send for real on nearly every test run. There's no inbox to
    read it from (e2e gets tokens from the test-only endpoints in
    api/routers/testing/api.py instead), so it's pure waste, and burns
    through Resend's daily quota fast across a full `just e2e` run."""

    async def send(
        self,
        to: str,
        subject: str,
        html: str,
        text: str,
        inline_images: Sequence[InlineImage] = (),
        headers: Mapping[str, str] | None = None,
        idempotency_key: str | None = None,
    ) -> str | None:
        logger.info("Skipping real email send to %s (enable_test_endpoints)", to)
        return None


def _build_sender() -> EmailSender:
    if get_app_settings().enable_test_endpoints:
        return NullEmailSender()
    return ResendEmailSender()


@lru_cache
def get_email_sender() -> EmailSender:
    """The app's one email sender, built on first use."""
    return _build_sender()
