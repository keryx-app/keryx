"""Emails sent to Keryx's admin (not to readers) when something happens
they want to hear about. The recipient is `ADMIN_NOTIFICATION_EMAIL`;
when it's unset, nothing is sent."""

import logging
import uuid
from datetime import UTC, datetime

from api.domains.newsletters.service.email_templates import render_new_account_email
from api.platform.email import get_email_sender
from api.platform.settings import get_email_settings

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(UTC)


async def notify_admin_of_new_account(user_id: uuid.UUID, email: str) -> None:
    """Emails the admin that `email` just created an account. Raises if
    the send fails; the caller decides whether that matters (registration
    treats it as best-effort). The idempotency key stops a retried call
    from notifying twice for the same user."""
    settings = get_email_settings()
    recipient = settings.admin_notification_email
    if not recipient:
        logger.debug("No ADMIN_NOTIFICATION_EMAIL set; skipping new-account notice")
        return

    rendered = render_new_account_email(
        email=email,
        user_id=str(user_id),
        registered_at=_now(),
        admin_url=f"{settings.frontend_url}/admin",
    )
    await get_email_sender().send(
        to=recipient,
        subject=rendered.subject,
        html=rendered.html,
        text=rendered.text,
        inline_images=rendered.inline_images,
        idempotency_key=f"new-account/{user_id}",
    )
