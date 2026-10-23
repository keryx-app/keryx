"""Transactional email delivery via the Resend Python SDK.

Called from `UserManager.on_after_forgot_password` and
`on_after_request_verify` (`api/auth.py`). Uses the SDK's `send_async`,
backed by httpx (already a project dependency) -- not the SDK's default
synchronous `send`, which would block the event loop.
"""

import logging

import resend

from api.settings import get_app_settings, get_email_settings

logger = logging.getLogger(__name__)


async def send_email(to: str, subject: str, html: str, text: str) -> None:
    """Sends one email via Resend, with an HTML body and a plain-text
    alternative (HTML-only mail scores worse with spam filters). Raises
    `resend.exceptions.ResendError` on a Resend-side failure; the caller
    decides what to do about it.

    No-ops when `AppSettings.enable_test_endpoints` is true. e2e drives real
    signup and "resend verification email" flows through the actual
    endpoints (onboarding.spec.ts, verify-email.spec.ts), which would
    otherwise call this for real on nearly every test run -- there's no
    inbox to read it from (e2e obtains tokens via the test-only endpoints in
    api/routers/testing/api.py instead), so it's pure waste, and burns
    through Resend's daily quota fast across a full `just e2e` run's many
    accounts x browser projects.
    """
    if get_app_settings().enable_test_endpoints:
        logger.info("Skipping real email send to %s (enable_test_endpoints)", to)
        return

    settings = get_email_settings()
    resend.api_key = settings.resend_api_key
    await resend.Emails.send_async(
        {
            "from": settings.email_from_address,
            "to": [to],
            "subject": subject,
            "html": html,
            "text": text,
        }
    )
