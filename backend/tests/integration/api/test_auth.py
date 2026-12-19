"""Integration tests for `UserManager` hooks in api/auth.py that aren't
about email verification (see routers/test_auth_verify.py for those).

The email sender is faked so registering never calls Resend."""

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi_users_db_sqlalchemy import SQLAlchemyUserDatabase
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth import UserManager
from api.domains.users.crud.subscriptions import select_subscription_by_user_id
from api.main import app
from infrastructure.models.subscription import Plan
from infrastructure.models.user import Bookmark, User, selected_tags
from tests.fakes import FakeEmailSender


@pytest.fixture(autouse=True)
async def _cleanup_users(db_session: AsyncSession):
    """Registered users aren't covered by any shared fixture's teardown.
    Deleting them cascades to `subscriptions`."""
    yield
    await db_session.execute(delete(Bookmark))
    await db_session.execute(delete(selected_tags))
    await db_session.execute(delete(User))
    await db_session.commit()


async def test_register_puts_the_new_user_on_the_free_plan(monkeypatch, db_session):
    monkeypatch.setattr("api.platform.email._build_sender", lambda: FakeEmailSender())

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/auth/register",
            json={"email": "new-user@example.com", "password": "s3cr3t-password"},
        )

    assert response.status_code == 201
    subscription = await select_subscription_by_user_id(
        uuid.UUID(response.json()["id"]), db_session
    )
    assert subscription is not None
    assert subscription.plan == Plan.FREE


async def test_register_notifies_the_admin_of_the_new_account(monkeypatch):
    monkeypatch.setattr("api.platform.email._build_sender", lambda: FakeEmailSender())
    notify = AsyncMock()
    monkeypatch.setattr("api.auth.notify_admin_of_new_account", notify)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/auth/register",
            json={"email": "new-user@example.com", "password": "s3cr3t-password"},
        )

    assert response.status_code == 201
    notify.assert_awaited_once_with(
        uuid.UUID(response.json()["id"]), "new-user@example.com"
    )


async def test_register_still_succeeds_when_the_admin_notification_fails(
    monkeypatch, db_session
):
    monkeypatch.setattr("api.platform.email._build_sender", lambda: FakeEmailSender())
    monkeypatch.setattr(
        "api.auth.notify_admin_of_new_account",
        AsyncMock(side_effect=RuntimeError("Resend is down")),
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/auth/register",
            json={"email": "new-user@example.com", "password": "s3cr3t-password"},
        )

    assert response.status_code == 201
    subscription = await select_subscription_by_user_id(
        uuid.UUID(response.json()["id"]), db_session
    )
    assert subscription is not None


async def test_login_requests_a_login_refresh(monkeypatch, db_session):
    refresh = AsyncMock()
    monkeypatch.setattr("api.auth.request_login_refresh", refresh)
    manager = UserManager(SQLAlchemyUserDatabase(db_session, User))
    user = SimpleNamespace(id=uuid.uuid4())

    await manager.on_after_login(user)

    refresh.assert_awaited_once_with(user.id)
