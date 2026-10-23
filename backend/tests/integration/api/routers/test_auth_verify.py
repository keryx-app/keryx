"""Integration tests for email verification (fastapi_users' built-in verify
router, already wired in api/routers/auth/api.py).

`UserManager.on_after_register` starts verification by calling
`self.request_verify(...)`, and `on_after_request_verify` calls
`api.services.email.send_email` directly. These tests patch that call so no
real network call to Resend is made, and recover the verification token
from the verification link embedded in the captured call's `html` argument
(the real email would otherwise turn it into a clickable link for the
user).
"""

import logging
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi_users.password import PasswordHelper
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from api.main import app
from infrastructure.models.user import Bookmark, User, Vote, selected_tags

_password_helper = PasswordHelper()


@pytest.fixture(autouse=True)
async def _cleanup_users(db_session: AsyncSession):
    """Every test in this file either registers a user via the real
    `/auth/register` endpoint or inserts one directly (`unverified_user`
    below) -- neither path is covered by an existing fixture's teardown, so
    without this, a user row from one test (e.g. a repeated email) would
    break a later test in the same file."""
    yield
    await db_session.execute(delete(Vote))
    await db_session.execute(delete(Bookmark))
    await db_session.execute(delete(selected_tags))
    await db_session.execute(delete(User))
    await db_session.commit()


@pytest.fixture
async def unverified_user(db_session: AsyncSession) -> User:
    """A real, persisted, *unverified* user -- the shared `test_user`
    fixture (tests/integration/api/conftest.py) is `is_verified=True`,
    which is wrong for these tests."""
    user = User(
        email="unverified@example.com",
        hashed_password=_password_helper.hash("s3cr3t-password"),
        is_active=True,
        is_superuser=False,
        is_verified=False,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


async def post_register(email: str, password: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            "/auth/register", json={"email": email, "password": password}
        )


async def post_request_verify_token(email: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/auth/request-verify-token", json={"email": email})


async def post_verify(token: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/auth/verify", json={"token": token})


def mock_send_email(monkeypatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr("api.auth.send_email", mock)
    return mock


def token_from(mock: AsyncMock) -> str:
    html = mock.await_args.kwargs["html"]
    return html.split("token=")[1].split('"')[0]


async def test_register_sends_verification_email(monkeypatch):
    mock = mock_send_email(monkeypatch)

    response = await post_register("new-user@example.com", "s3cr3t-password")

    assert response.status_code == 201
    mock.assert_awaited_once()
    assert mock.await_args.kwargs["to"] == "new-user@example.com"
    assert "token=" in mock.await_args.kwargs["html"]
    assert mock.await_args.kwargs["subject"] == "Confirm your email address for Keryx"
    assert "token=" in mock.await_args.kwargs["text"]


async def test_register_then_verify_round_trip(monkeypatch):
    mock = mock_send_email(monkeypatch)

    register_response = await post_register("new-user@example.com", "s3cr3t-password")
    assert register_response.status_code == 201

    verify_response = await post_verify(token_from(mock))

    assert verify_response.status_code == 200
    assert verify_response.json()["is_verified"] is True


async def test_register_succeeds_even_when_verification_email_fails(monkeypatch):
    monkeypatch.setattr(
        "api.auth.send_email", AsyncMock(side_effect=RuntimeError("boom"))
    )

    response = await post_register("new-user@example.com", "s3cr3t-password")

    assert response.status_code == 201


async def test_request_verify_token_sends_a_new_email(unverified_user, monkeypatch):
    mock = mock_send_email(monkeypatch)

    response = await post_request_verify_token(unverified_user.email)

    assert response.status_code == 202
    mock.assert_awaited_once()
    assert mock.await_args.kwargs["to"] == unverified_user.email


async def test_request_verify_token_does_not_email_an_already_verified_user(
    test_user, monkeypatch
):
    mock = mock_send_email(monkeypatch)

    response = await post_request_verify_token(test_user.email)

    assert response.status_code == 202
    mock.assert_not_awaited()


async def test_verify_rejects_unknown_token():
    response = await post_verify("not-a-real-token")

    assert response.status_code == 400
    assert response.json()["detail"] == "VERIFY_USER_BAD_TOKEN"


async def test_verify_logs_confirmation(monkeypatch, caplog):
    mock = mock_send_email(monkeypatch)
    await post_register("new-user@example.com", "s3cr3t-password")
    token = token_from(mock)

    with caplog.at_level(logging.INFO, logger="api.auth"):
        response = await post_verify(token)

    assert response.status_code == 200
    assert "has verified their email" in caplog.text
