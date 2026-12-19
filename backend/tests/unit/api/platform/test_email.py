"""Unit tests for the Resend email wrapper (api/platform/email.py). The
Resend SDK call is mocked throughout -- exercising it for real means
calling the live Resend API, which unit tests must never do."""

from unittest.mock import AsyncMock, patch

import pytest
import resend

from api.platform.email import (
    InlineImage,
    NullEmailSender,
    ResendEmailSender,
    _build_sender,
)
from api.platform.settings import AppSettings, EmailSettings


def _fake_settings() -> EmailSettings:
    return EmailSettings(
        resend_api_key="re_test_key",
        email_from_address="Keryx <noreply@keryx.app>",
        frontend_url="http://localhost",
    )


def _fake_app_settings(*, enable_test_endpoints: bool) -> AppSettings:
    return AppSettings(enable_test_endpoints=enable_test_endpoints)


async def test_resend_sender_calls_resend_with_expected_payload():
    mock_send = AsyncMock(return_value={"id": "email-id"})

    with (
        patch("api.platform.email.get_email_settings", return_value=_fake_settings()),
        patch.object(resend.Emails, "send_async", mock_send),
    ):
        await ResendEmailSender().send(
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


async def test_resend_sender_propagates_resend_errors():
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
        patch.object(resend.Emails, "send_async", mock_send),
        pytest.raises(resend.exceptions.ResendError),
    ):
        await ResendEmailSender().send(
            "user@example.com", "Reset your password", "<p>link</p>", "link"
        )


async def test_resend_sender_attaches_inline_images_as_base64():
    mock_send = AsyncMock(return_value={"id": "email-id"})
    logo = InlineImage(content_id="logo", filename="logo.png", content=b"\x89PNG")

    with (
        patch("api.platform.email.get_email_settings", return_value=_fake_settings()),
        patch.object(resend.Emails, "send_async", mock_send),
    ):
        await ResendEmailSender().send(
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


async def test_resend_sender_returns_the_resend_id():
    mock_send = AsyncMock(return_value={"id": "email-id"})

    with (
        patch("api.platform.email.get_email_settings", return_value=_fake_settings()),
        patch.object(resend.Emails, "send_async", mock_send),
    ):
        resend_id = await ResendEmailSender().send(
            "user@example.com", "Subject", "<p>x</p>", "x"
        )

    assert resend_id == "email-id"


async def test_resend_sender_passes_custom_headers():
    mock_send = AsyncMock(return_value={"id": "email-id"})
    headers = {
        "List-Unsubscribe": "<https://keryx.app/api/newsletter/unsubscribe?token=t>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }

    with (
        patch("api.platform.email.get_email_settings", return_value=_fake_settings()),
        patch.object(resend.Emails, "send_async", mock_send),
    ):
        await ResendEmailSender().send(
            "user@example.com", "Subject", "<p>x</p>", "x", headers=headers
        )

    params = mock_send.await_args.args[0]
    assert params["headers"] == headers


async def test_resend_sender_passes_the_idempotency_key_as_a_send_option():
    mock_send = AsyncMock(return_value={"id": "email-id"})

    with (
        patch("api.platform.email.get_email_settings", return_value=_fake_settings()),
        patch.object(resend.Emails, "send_async", mock_send),
    ):
        await ResendEmailSender().send(
            "user@example.com",
            "Subject",
            "<p>x</p>",
            "x",
            idempotency_key="delivery-1",
        )

    assert mock_send.await_args.args[1] == {"idempotency_key": "delivery-1"}


@pytest.mark.parametrize(
    ("enable_test_endpoints", "sender_type"),
    [(True, NullEmailSender), (False, ResendEmailSender)],
)
def test_the_sender_sends_nothing_while_test_endpoints_are_enabled(
    enable_test_endpoints, sender_type
):
    with patch(
        "api.platform.email.get_app_settings",
        return_value=_fake_app_settings(enable_test_endpoints=enable_test_endpoints),
    ):
        assert isinstance(_build_sender(), sender_type)


async def test_the_null_sender_never_calls_resend():
    mock_send = AsyncMock(return_value={"id": "email-id"})

    with patch.object(resend.Emails, "send_async", mock_send):
        resend_id = await NullEmailSender().send(
            "user@example.com", "Subject", "<p>x</p>", "x"
        )

    assert resend_id is None
    mock_send.assert_not_awaited()
