"""Integration tests for the forgot-password / reset-password round trip
(fastapi_users' built-in routers, wired in api/routers/auth/api.py).

`/forgot-password` never returns the reset token in its response (by
design -- doing so would let anyone reset any account's password just by
knowing their email). These tests recover it the same way the real
delivery mechanism will (see Task 4): by monkeypatching
`UserManager.on_after_forgot_password` to capture its `token` argument
before letting the real hook run.
"""

import httpx
from httpx import ASGITransport, AsyncClient

from api.auth import UserManager
from api.main import app
from infrastructure.models.user import User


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


def capture_reset_token(monkeypatch) -> list[str]:
    captured: list[str] = []
    original = UserManager.on_after_forgot_password

    async def fake_on_after_forgot_password(self, user, token, request=None):
        captured.append(token)
        return await original(self, user, token, request)

    monkeypatch.setattr(
        UserManager, "on_after_forgot_password", fake_on_after_forgot_password
    )
    return captured


async def test_forgot_password_then_reset_password_round_trip(
    test_user: User, monkeypatch
):
    captured = capture_reset_token(monkeypatch)

    forgot_response = await post_forgot_password(test_user.email)
    assert forgot_response.status_code == 202
    assert len(captured) == 1

    reset_response = await post_reset_password(captured[0], "new-s3cr3t-password")

    assert reset_response.status_code == 200


async def test_reset_password_rejects_unknown_token():
    response = await post_reset_password("not-a-real-token", "new-s3cr3t-password")

    assert response.status_code == 400
