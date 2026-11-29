"""Shared fixtures for tests under `tests/integration/api/crud` and
`tests/integration/api/routers` that need a real, persisted user:
`test_user` for crud-layer tests that call `api/domains/users/crud/users.py` functions
directly, `authenticated_user` for router-layer tests that go through
the ASGI app, and `superuser`/`authenticated_superuser`/
`authenticated_non_superuser` for `/admin/*` cookie-auth tests (see
api/dependencies.py::verify_admin_access).

## Why a dependency override instead of a real login

`authenticated_user` overrides FastAPI's `get_current_user` dependency
instead of driving fastapi_users' cookie-based register/login flow. That
flow is its own concern (not part of the features under test here, and not
covered by an existing integration test to mirror), and overriding only the
dependency still leaves the endpoint, service, crud, and database layers
below it exercised for real -- no mocking of the DB.
`authenticated_superuser`/`authenticated_non_superuser` do the same thing
but override `get_current_user_optional`, the dependency `verify_admin_access`
actually depends on.

## Isolation

`selected_tags` (which stores each user's per-tag feed preference) has a
foreign key to `users`, so it must be cleared before the `users` table to
avoid violating that constraint. `test_user`'s and `superuser`'s teardown
does this and runs *before* the parent `tests/integration/conftest.py`
`db_session` fixture's own teardown (which clears `tags`), since pytest
tears fixtures down in the reverse of their setup order and both depend on
`db_session`.
"""

import secrets
from unittest.mock import AsyncMock, patch

import pytest
from fastapi_users.password import PasswordHelper
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_user, get_current_user_optional
from api.domains.users.crud.subscriptions import insert_subscription
from api.main import app
from api.platform.pubsub import get_redis_client
from infrastructure.models.subscription import Plan
from infrastructure.models.user import (
    AccessToken,
    Bookmark,
    StoryBookmark,
    User,
    selected_regions,
    selected_tags,
)

_password_helper = PasswordHelper()


@pytest.fixture(autouse=True)
def fresh_redis_client():
    """`get_redis_client` is cached, and its connections belong to the event
    loop of the test that first published. Each test gets its own loop, so a
    later SSE test would read through a dead connection. A fresh client per
    test keeps them independent."""
    get_redis_client.cache_clear()
    yield
    get_redis_client.cache_clear()


@pytest.fixture
async def test_user(db_session: AsyncSession) -> User:
    """A real, persisted `User` row to own subscriptions in these tests.

    Hashes the password with `PasswordHelper` -- the same helper
    fastapi_users' `UserManager` uses (see api/auth.py) -- rather than going
    through the registration endpoint, since these tests are about the
    tags relationship, not the auth/registration flow.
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
    # Every real user has a subscription (api/auth.py, KER-161); summary
    # quota checks fail loudly without one.
    await insert_subscription(user.id, Plan.FREE, db_session)
    try:
        yield user
    finally:
        await db_session.execute(delete(Bookmark))
        await db_session.execute(delete(StoryBookmark))
        await db_session.execute(delete(selected_tags))
        await db_session.execute(delete(selected_regions))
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


@pytest.fixture
async def session_cookie(test_user: User, db_session: AsyncSession) -> dict[str, str]:
    """A real login session for `test_user`: an `access_tokens` row and the
    auth cookie that carries it. For tests that need fastapi-users' real
    `get_current_user` (and its DB lookups) rather than the override in
    `authenticated_user`. The row goes when `test_user` is deleted
    (`ondelete="cascade"`)."""
    token = secrets.token_urlsafe()
    db_session.add(AccessToken(token=token, user_id=test_user.id))
    await db_session.commit()
    return {"fastapiusersauth": token}


@pytest.fixture
async def superuser(db_session: AsyncSession) -> User:
    """A real, persisted `User` row with `is_superuser=True`, distinct from
    `test_user`, for `/admin/*` cookie-auth tests."""
    user = User(
        email="admin@example.com",
        hashed_password=_password_helper.hash("s3cr3t-password"),
        is_active=True,
        is_superuser=True,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    try:
        yield user
    finally:
        await db_session.execute(delete(Bookmark))
        await db_session.execute(delete(StoryBookmark))
        await db_session.execute(delete(selected_tags))
        await db_session.execute(delete(selected_regions))
        await db_session.execute(delete(User))
        await db_session.commit()


@pytest.fixture
def authenticated_superuser(superuser: User) -> User:
    """`superuser`, wired up as the current cookie-authenticated request
    user -- used to assert `/admin/*` accepts a superuser session in place
    of the API key."""
    app.dependency_overrides[get_current_user_optional] = lambda: superuser
    try:
        yield superuser
    finally:
        del app.dependency_overrides[get_current_user_optional]


@pytest.fixture
def authenticated_non_superuser(test_user: User) -> User:
    """`test_user` (`is_superuser=False`), wired up as the current
    cookie-authenticated request user -- used to assert `/admin/*` returns
    403 (not 401) for a logged-in user who isn't a superuser."""
    app.dependency_overrides[get_current_user_optional] = lambda: test_user
    try:
        yield test_user
    finally:
        del app.dependency_overrides[get_current_user_optional]


@pytest.fixture(autouse=True)
def story_texts_inngest_client():
    """Rebuilds now ask for story texts (KER-179). Integration tests must not
    send real Inngest events, so the client is a mock. Tests can assert on
    `story_texts_inngest_client.send`."""
    client = AsyncMock()
    with patch(
        "api.domains.ranking.service.story_texts.get_inngest_client",
        return_value=client,
    ):
        yield client
