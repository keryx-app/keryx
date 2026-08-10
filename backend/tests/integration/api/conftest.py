"""Shared fixtures for tests under `tests/integration/api/crud` and
`tests/integration/api/routers` that need a real, persisted user (the
`/users/me/news-sources` feature): `test_user` for crud-layer tests that call
`api/crud/users.py` functions directly, and `authenticated_user` for
router-layer tests that go through the ASGI app.

## Why a dependency override instead of a real login

`authenticated_user` overrides FastAPI's `get_current_user` dependency
instead of driving fastapi_users' cookie-based register/login flow. That
flow is its own concern (not part of the news-sources feature under test
here, and not covered by an existing integration test to mirror), and
overriding only the dependency still leaves the endpoint, service, crud, and
database layers below it exercised for real -- no mocking of the DB.

## Isolation

`selected_news_sources` (the many-to-many table between `users` and
`news_sources`) and `selected_tags` (the many-to-many table between `users`
and `tags`) each have foreign keys to both `users` and their other side, so
they must be cleared before either of those tables to avoid violating those
constraints. `test_user`'s teardown does this and runs *before* the parent
`tests/integration/conftest.py` `db_session` fixture's own teardown (which
clears `news_sources`/`tags`), since pytest tears fixtures down in the
reverse of their setup order and `test_user` depends on `db_session`.
"""

import pytest
from fastapi_users.password import PasswordHelper
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_user
from api.main import app
from infrastructure.models.user import User, selected_news_sources, selected_tags

_password_helper = PasswordHelper()


@pytest.fixture
async def test_user(db_session: AsyncSession) -> User:
    """A real, persisted `User` row to own subscriptions in these tests.

    Hashes the password with `PasswordHelper` -- the same helper
    fastapi_users' `UserManager` uses (see api/auth.py) -- rather than going
    through the registration endpoint, since these tests are about the
    news-sources relationship, not the auth/registration flow.
    """
    user = User(
        email="subscriber@example.com",
        hashed_password=_password_helper.hash("s3cr3t-password"),
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    try:
        yield user
    finally:
        await db_session.execute(delete(selected_news_sources))
        await db_session.execute(delete(selected_tags))
        await db_session.execute(delete(User))
        await db_session.commit()


@pytest.fixture
def authenticated_user(test_user: User) -> User:
    """`test_user`, wired up as the current request's authenticated user."""
    app.dependency_overrides[get_current_user] = lambda: test_user
    try:
        yield test_user
    finally:
        del app.dependency_overrides[get_current_user]
