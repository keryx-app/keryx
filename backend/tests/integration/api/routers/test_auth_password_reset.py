"""Integration tests for the forgot-password / reset-password round trip
(fastapi_users' built-in routers, wired in api/routers/auth/api.py).

`UserManager.on_after_forgot_password` sends through `get_email_sender()`.
These tests swap in a `FakeEmailSender` so no real network call to Resend
is made, and recover the reset token from the reset link embedded in the
captured call's `html` argument (the real email would otherwise turn it
into a clickable link for the user).
"""

import logging
from unittest.mock import AsyncMock

import httpx
from httpx import ASGITransport, AsyncClient

from api.main import app
from infrastructure.models.user import User
from tests.fakes import FakeEmailSender


async def post_forgot_password(email: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/auth/forgot-password", json={"email": email})


async def post_reset_password(token: str, password: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            "/auth/reset-password", json={"token": token, "password": password}
        )


def mock_send_email(monkeypatch) -> AsyncMock:
    sender = FakeEmailSender()
    monkeypatch.setattr("api.platform.email._build_sender", lambda: sender)
    return sender.send


def token_from(mock: AsyncMock) -> str:
    html = mock.await_args.kwargs["html"]
    return html.split("token=")[1].split('"')[0]


async def test_forgot_password_sends_reset_email(test_user: User, monkeypatch):
    mock = mock_send_email(monkeypatch)

    response = await post_forgot_password(test_user.email)

    assert response.status_code == 202
    mock.assert_awaited_once()
    assert mock.await_args.kwargs["to"] == test_user.email
    assert "token=" in mock.await_args.kwargs["html"]
    assert mock.await_args.kwargs["subject"] == "Reset your Keryx password"
    assert "token=" in mock.await_args.kwargs["text"]


async def test_forgot_password_then_reset_password_round_trip(
    test_user: User, monkeypatch
):
    mock = mock_send_email(monkeypatch)

    forgot_response = await post_forgot_password(test_user.email)
    assert forgot_response.status_code == 202

    reset_response = await post_reset_password(token_from(mock), "new-s3cr3t-password")

    assert reset_response.status_code == 200


async def test_forgot_password_succeeds_even_when_send_email_fails(
    test_user: User, monkeypatch
):
    mock_send_email(monkeypatch).side_effect = RuntimeError("boom")

    response = await post_forgot_password(test_user.email)

    assert response.status_code == 202


async def test_reset_password_rejects_unknown_token():
    response = await post_reset_password("not-a-real-token", "new-s3cr3t-password")

    assert response.status_code == 400


async def test_reset_password_logs_confirmation(test_user: User, monkeypatch, caplog):
    mock = mock_send_email(monkeypatch)
    await post_forgot_password(test_user.email)
    token = token_from(mock)

    with caplog.at_level(logging.INFO, logger="api.auth"):
        response = await post_reset_password(token, "new-s3cr3t-password")

    assert response.status_code == 200
    assert f"User {test_user.id} has reset their password." in caplog.text
