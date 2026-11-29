"""Unit tests for the admin notifications
(api/domains/newsletters/service/admin_notifications.py).
`send_email` and the settings are mocked, so nothing reaches Resend."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
import resend

from api.domains.newsletters.service.admin_notifications import (
    notify_admin_of_new_account,
)
from api.platform.settings import EmailSettings

USER_ID = uuid.UUID("0b7c9f1e-1234-4abc-9def-0123456789ab")


def _settings(admin_notification_email: str | None) -> EmailSettings:
    return EmailSettings(
        resend_api_key="re_test_key",
        frontend_url="https://keryx.app",
        admin_notification_email=admin_notification_email,
    )


async def test_sends_the_new_account_email_to_the_admin_address():
    send = AsyncMock()

    with (
        patch(
            "api.domains.newsletters.service.admin_notifications.get_email_settings",
            return_value=_settings("admin@keryx.app"),
        ),
        patch("api.domains.newsletters.service.admin_notifications.send_email", send),
    ):
        await notify_admin_of_new_account(USER_ID, "maria@example.com")

    send.assert_awaited_once()
    kwargs = send.await_args.kwargs
    assert kwargs["to"] == "admin@keryx.app"
    assert kwargs["subject"] == "New Keryx account: maria@example.com"
    assert "maria@example.com" in kwargs["text"]
    assert str(USER_ID) in kwargs["text"]
    assert "https://keryx.app/admin" in kwargs["text"]
    assert kwargs["idempotency_key"] == f"new-account/{USER_ID}"


async def test_stamps_the_email_with_the_current_time():
    send = AsyncMock()
    now = datetime(2026, 11, 29, 14, 5, tzinfo=UTC)

    with (
        patch(
            "api.domains.newsletters.service.admin_notifications.get_email_settings",
            return_value=_settings("admin@keryx.app"),
        ),
        patch("api.domains.newsletters.service.admin_notifications.send_email", send),
        patch(
            "api.domains.newsletters.service.admin_notifications._now", return_value=now
        ),
    ):
        await notify_admin_of_new_account(USER_ID, "maria@example.com")

    assert "29 Nov 2026, 14:05 UTC" in send.await_args.kwargs["text"]


async def test_does_nothing_when_no_admin_address_is_configured():
    send = AsyncMock()

    with (
        patch(
            "api.domains.newsletters.service.admin_notifications.get_email_settings",
            return_value=_settings(None),
        ),
        patch("api.domains.newsletters.service.admin_notifications.send_email", send),
    ):
        await notify_admin_of_new_account(USER_ID, "maria@example.com")

    send.assert_not_awaited()


async def test_propagates_send_failures_to_the_caller():
    send = AsyncMock(
        side_effect=resend.exceptions.ResendError(
            code=500,
            error_type="application_error",
            message="boom",
            suggested_action="retry",
        )
    )

    with (
        patch(
            "api.domains.newsletters.service.admin_notifications.get_email_settings",
            return_value=_settings("admin@keryx.app"),
        ),
        patch("api.domains.newsletters.service.admin_notifications.send_email", send),
        pytest.raises(resend.exceptions.ResendError),
    ):
        await notify_admin_of_new_account(USER_ID, "maria@example.com")
