"""Integration tests for the test-only /testing/* endpoints.

These exist only so e2e can obtain a real, valid email-verification token
without a real inbox to click a link from (see
docs/superpowers/plans/2026-09-26-email-verification.md), and then exercise
the actual `POST /auth/verify` endpoint with it -- unlike a direct DB write,
this covers the real verify flow end to end. Gated by `verify_test_api_key`
(api/dependencies.py) and only mounted at all when
`AppSettings.enable_test_endpoints` is true (api/main.py); the integration
test env sets ENABLE_TEST_ENDPOINTS=true (see tests/integration/conftest.py).
"""

from datetime import UTC, datetime

import httpx
import pytest
from fastapi_users.password import PasswordHelper
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.bookmarks import (
    insert_story_bookmark,
    select_story_bookmark,
)
from api.domains.stories.crud.breaking import select_actively_breaking_update_ids
from api.domains.stories.crud.texts import select_story_texts
from api.main import app
from infrastructure.models.user import User
from tests.integration.api.story_helpers import StoryWorld

ADMIN_API_KEY = "test-admin-api-key"
_password_helper = PasswordHelper()


@pytest.fixture(autouse=True)
async def _cleanup_users(db_session: AsyncSession):
    yield
    await db_session.execute(delete(User))
    await db_session.commit()


@pytest.fixture
async def unverified_user(db_session: AsyncSession) -> User:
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


async def post_verification_token(
    email: str, headers: dict[str, str] | None = None
) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            "/testing/users/verification-token",
            json={"email": email},
            headers={"X-API-Key": ADMIN_API_KEY} if headers is None else headers,
        )


async def post_verify(token: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/auth/verify", json={"token": token})


async def test_generates_a_token_that_the_real_verify_endpoint_accepts(
    unverified_user,
):
    token_response = await post_verification_token(unverified_user.email)
    assert token_response.status_code == 200
    token = token_response.json()["token"]

    verify_response = await post_verify(token)

    assert verify_response.status_code == 200
    assert verify_response.json()["is_verified"] is True


async def test_rejects_a_missing_api_key(unverified_user):
    response = await post_verification_token(unverified_user.email, headers={})

    assert response.status_code == 401


async def test_returns_404_for_an_unknown_email():
    response = await post_verification_token("no-such-user@example.com")

    assert response.status_code == 404


async def post_story_text(
    body: dict, headers: dict[str, str] | None = None
) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            "/testing/story-text",
            json=body,
            headers={"X-API-Key": ADMIN_API_KEY} if headers is None else headers,
        )


async def test_story_text_endpoint_stores_the_text(db_session: AsyncSession):
    world = StoryWorld(db_session)
    tag = await world.tag("Testing Endpoint Tag")
    entries = [await world.entry(tag), await world.entry(tag)]
    update_id = await world.group("Grouping headline", tag, entries)

    response = await post_story_text(
        {"item_id": update_id, "headline": "Headline", "summary": "Summary."}
    )

    assert response.status_code == 204
    db_session.expire_all()
    text = (await select_story_texts([update_id], db_session))[update_id]
    # The testing endpoint replaces the headline, so e2e can watch it change.
    assert (text.headline, text.summary) == ("Headline", "Summary.")


async def test_story_text_endpoint_rejects_a_missing_api_key():
    response = await post_story_text(
        {"item_id": "story-e2e", "headline": "H", "summary": "S."}, headers={}
    )

    assert response.status_code == 401


async def post_last_seen(
    body: dict, headers: dict[str, str] | None = None
) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            "/testing/users/last-seen",
            json=body,
            headers={"X-API-Key": ADMIN_API_KEY} if headers is None else headers,
        )


async def test_last_seen_endpoint_sets_the_previous_visit(
    db_session: AsyncSession, unverified_user
):
    response = await post_last_seen(
        {"email": unverified_user.email, "last_seen_at": "2026-11-20T12:00:00Z"}
    )

    assert response.status_code == 204
    await db_session.refresh(unverified_user)
    assert unverified_user.last_seen_at == datetime(2026, 11, 20, 12, tzinfo=UTC)


async def test_last_seen_endpoint_returns_404_for_an_unknown_email():
    response = await post_last_seen(
        {"email": "no-such-user@example.com", "last_seen_at": "2026-11-20T12:00:00Z"}
    )

    assert response.status_code == 404


async def test_last_seen_endpoint_rejects_a_missing_api_key(unverified_user):
    response = await post_last_seen(
        {"email": unverified_user.email, "last_seen_at": "2026-11-20T12:00:00Z"},
        headers={},
    )

    assert response.status_code == 401


async def post_story_bookmark_seen(
    body: dict, headers: dict[str, str] | None = None
) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            "/testing/story-bookmarks/seen",
            json=body,
            headers={"X-API-Key": ADMIN_API_KEY} if headers is None else headers,
        )


async def test_story_bookmark_seen_endpoint_sets_when_the_story_was_opened(
    db_session: AsyncSession, unverified_user
):
    world = StoryWorld(db_session)
    story_id = await world.entry(await world.tag("Testing Politics"))
    user_id, email = unverified_user.id, unverified_user.email
    await insert_story_bookmark(user_id, story_id, db_session)

    response = await post_story_bookmark_seen(
        {"email": email, "story_id": story_id, "seen_at": "2026-11-20T12:00:00Z"}
    )

    assert response.status_code == 204
    db_session.expire_all()
    bookmark = await select_story_bookmark(user_id, story_id, db_session)
    assert bookmark.seen_at == datetime(2026, 11, 20, 12, tzinfo=UTC)


async def test_story_bookmark_seen_endpoint_404s_an_unknown_story_or_email(
    unverified_user,
):
    unknown_story = await post_story_bookmark_seen(
        {
            "email": unverified_user.email,
            "story_id": "missing",
            "seen_at": "2026-11-20T12:00:00Z",
        }
    )
    unknown_email = await post_story_bookmark_seen(
        {
            "email": "no-such-user@example.com",
            "story_id": "missing",
            "seen_at": "2026-11-20T12:00:00Z",
        }
    )

    assert (unknown_story.status_code, unknown_email.status_code) == (404, 404)


async def test_story_bookmark_seen_endpoint_rejects_a_missing_api_key(
    unverified_user,
):
    response = await post_story_bookmark_seen(
        {
            "email": unverified_user.email,
            "story_id": "missing",
            "seen_at": "2026-11-20T12:00:00Z",
        },
        headers={},
    )

    assert response.status_code == 401


async def post_breaking(
    body: dict, headers: dict[str, str] | None = None
) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            "/testing/story-updates/breaking",
            json=body,
            headers={"X-API-Key": ADMIN_API_KEY} if headers is None else headers,
        )


async def test_breaking_endpoint_flags_and_unflags_updates(db_session: AsyncSession):
    world = StoryWorld(db_session)
    tag = await world.tag("Testing Breaking Tag")
    update_id = await world.group("Quake", tag, [await world.entry(tag)])

    flagged = await post_breaking({"update_ids": [update_id], "is_breaking": True})
    db_session.expire_all()
    after_flag = await select_actively_breaking_update_ids(
        [update_id], datetime.now(UTC), db_session
    )
    cleared = await post_breaking({"update_ids": [update_id], "is_breaking": False})
    db_session.expire_all()
    after_clear = await select_actively_breaking_update_ids(
        [update_id], datetime.now(UTC), db_session
    )

    assert (flagged.status_code, cleared.status_code) == (204, 204)
    assert after_flag == {update_id}
    assert after_clear == set()


async def test_breaking_endpoint_rejects_a_missing_api_key():
    response = await post_breaking(
        {"update_ids": ["u-1"], "is_breaking": True}, headers={}
    )

    assert response.status_code == 401
