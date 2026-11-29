"""Unit tests for the Resend email wrapper (api/services/email.py). The
Resend SDK call is mocked throughout -- exercising it for real means
calling the live Resend API, which unit tests must never do."""

from unittest.mock import AsyncMock, patch

import pytest
import resend

from api.platform.email import InlineImage, send_email
from api.platform.settings import AppSettings, EmailSettings


def _fake_settings() -> EmailSettings:
    return EmailSettings(
        resend_api_key="re_test_key",
        email_from_address="Keryx <noreply@keryx.app>",
        frontend_url="http://localhost",
    )


def _fake_app_settings(*, enable_test_endpoints: bool) -> AppSettings:
    return AppSettings(enable_test_endpoints=enable_test_endpoints)


async def test_send_email_calls_resend_with_expected_payload():
    mock_send = AsyncMock(return_value={"id": "email-id"})

    with (
        patch("api.platform.email.get_email_settings", return_value=_fake_settings()),
        patch(
            "api.platform.email.get_app_settings",
            return_value=_fake_app_settings(enable_test_endpoints=False),
        ),
        patch.object(resend.Emails, "send_async", mock_send),
    ):
        await send_email(
            "user@example.com", "Reset your password", "<p>link</p>", "link"
        )

    assert resend.api_key == "re_test_key"
    mock_send.assert_awaited_once_with(
        {
            "from": "Keryx <noreply@keryx.app>",
            "to": ["user@example.com"],
            "subject": "Reset your password",
            "html": "<p>link</p>",
            "text": "link",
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
        patch("api.platform.email.get_email_settings", return_value=_fake_settings()),
        patch(
            "api.platform.email.get_app_settings",
            return_value=_fake_app_settings(enable_test_endpoints=False),
        ),
        patch.object(resend.Emails, "send_async", mock_send),
        pytest.raises(resend.exceptions.ResendError),
    ):
        await send_email(
            "user@example.com", "Reset your password", "<p>link</p>", "link"
        )


async def test_send_email_skips_the_real_send_when_test_endpoints_are_enabled():
    mock_send = AsyncMock(return_value={"id": "email-id"})

    with (
        patch("api.platform.email.get_email_settings", return_value=_fake_settings()),
        patch(
            "api.platform.email.get_app_settings",
            return_value=_fake_app_settings(enable_test_endpoints=True),
        ),
        patch.object(resend.Emails, "send_async", mock_send),
    ):
        await send_email(
            "user@example.com", "Reset your password", "<p>link</p>", "link"
        )

    mock_send.assert_not_awaited()


async def test_send_email_attaches_inline_images_as_base64():
    mock_send = AsyncMock(return_value={"id": "email-id"})
    logo = InlineImage(content_id="logo", filename="logo.png", content=b"\x89PNG")

    with (
        patch("api.platform.email.get_email_settings", return_value=_fake_settings()),
        patch(
            "api.platform.email.get_app_settings",
            return_value=_fake_app_settings(enable_test_endpoints=False),
        ),
        patch.object(resend.Emails, "send_async", mock_send),
    ):
        await send_email(
            "user@example.com",
            "Reset your password",
            '<img src="cid:logo">',
            "link",
            inline_images=(logo,),
        )

    payload = mock_send.await_args.args[0]
    assert payload["attachments"] == [
        {"filename": "logo.png", "content": "iVBORw==", "content_id": "logo"}
    ]


async def test_send_email_returns_the_resend_id():
    mock_send = AsyncMock(return_value={"id": "email-id"})

    with (
        patch("api.platform.email.get_email_settings", return_value=_fake_settings()),
        patch(
            "api.platform.email.get_app_settings",
            return_value=_fake_app_settings(enable_test_endpoints=False),
        ),
        patch.object(resend.Emails, "send_async", mock_send),
    ):
        resend_id = await send_email("user@example.com", "Subject", "<p>x</p>", "x")

    assert resend_id == "email-id"


async def test_send_email_passes_custom_headers():
    mock_send = AsyncMock(return_value={"id": "email-id"})
    headers = {
        "List-Unsubscribe": "<https://keryx.app/api/newsletter/unsubscribe?token=t>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }

    with (
        patch("api.platform.email.get_email_settings", return_value=_fake_settings()),
        patch(
            "api.platform.email.get_app_settings",
            return_value=_fake_app_settings(enable_test_endpoints=False),
        ),
        patch.object(resend.Emails, "send_async", mock_send),
    ):
        await send_email(
            "user@example.com", "Subject", "<p>x</p>", "x", headers=headers
        )

    params = mock_send.await_args.args[0]
    assert params["headers"] == headers


async def test_send_email_passes_the_idempotency_key_as_a_send_option():
    mock_send = AsyncMock(return_value={"id": "email-id"})

    with (
        patch("api.platform.email.get_email_settings", return_value=_fake_settings()),
        patch(
            "api.platform.email.get_app_settings",
            return_value=_fake_app_settings(enable_test_endpoints=False),
        ),
        patch.object(resend.Emails, "send_async", mock_send),
    ):
        await send_email(
            "user@example.com",
            "Subject",
            "<p>x</p>",
            "x",
            idempotency_key="delivery-1",
        )

    assert mock_send.await_args.args[1] == {"idempotency_key": "delivery-1"}


async def test_send_email_returns_none_when_test_endpoints_are_enabled():
    mock_send = AsyncMock(return_value={"id": "email-id"})

    with (
        patch("api.platform.email.get_email_settings", return_value=_fake_settings()),
        patch(
            "api.platform.email.get_app_settings",
            return_value=_fake_app_settings(enable_test_endpoints=True),
        ),
        patch.object(resend.Emails, "send_async", mock_send),
    ):
        resend_id = await send_email("user@example.com", "Subject", "<p>x</p>", "x")

    assert resend_id is None
