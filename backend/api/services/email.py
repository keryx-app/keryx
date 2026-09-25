"""Transactional email delivery via the Resend Python SDK.

Called from `UserManager.on_after_forgot_password` (`api/auth.py`). Uses
the SDK's `send_async`, backed by httpx (already a project dependency) --
not the SDK's default synchronous `send`, which would block the event loop.
"""

import resend

from api.settings import get_email_settings


async def send_email(to: str, subject: str, html: str) -> None:
    """Sends one HTML email via Resend. Raises `resend.exceptions.ResendError`
    on a Resend-side failure; the caller decides what to do about it."""
    settings = get_email_settings()
    resend.api_key = settings.resend_api_key
    await resend.Emails.send_async(
        {
            "from": settings.email_from_address,
            "to": [to],
            "subject": subject,
            "html": html,
        }
    )
