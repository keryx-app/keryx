"""Unit tests for the Resend email wrapper (api/services/email.py). The
Resend SDK call is mocked throughout -- exercising it for real means
calling the live Resend API, which unit tests must never do."""

from unittest.mock import AsyncMock, patch

import pytest
import resend

from api.services.email import send_email
from api.settings import EmailSettings


def _fake_settings() -> EmailSettings:
    return EmailSettings(
        resend_api_key="re_test_key",
        email_from_address="Keryx <noreply@keryx.app>",
        frontend_url="http://localhost",
    )


async def test_send_email_calls_resend_with_expected_payload():
    mock_send = AsyncMock(return_value={"id": "email-id"})

    with (
        patch("api.services.email.get_email_settings", return_value=_fake_settings()),
        patch.object(resend.Emails, "send_async", mock_send),
    ):
        await send_email("user@example.com", "Reset your password", "<p>link</p>")

    assert resend.api_key == "re_test_key"
    mock_send.assert_awaited_once_with(
        {
            "from": "Keryx <noreply@keryx.app>",
            "to": ["user@example.com"],
            "subject": "Reset your password",
            "html": "<p>link</p>",
        }
    )


async def test_send_email_propagates_resend_errors():
    mock_send = AsyncMock(
        side_effect=resend.exceptions.ResendError(
            code=422,
            error_type="validation_error",
            message="Invalid `to` field",
            suggested_action="Check the `to` field",
        )
    )

    with (
        patch("api.services.email.get_email_settings", return_value=_fake_settings()),
        patch.object(resend.Emails, "send_async", mock_send),
        pytest.raises(resend.exceptions.ResendError),
    ):
        await send_email("user@example.com", "Reset your password", "<p>link</p>")
