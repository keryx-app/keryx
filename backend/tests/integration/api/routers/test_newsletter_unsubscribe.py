"""Integration tests for POST /newsletter/unsubscribe (routers/newsletter).
Real ASGI app + real Postgres. No login: the signed token is the only
credential. `test_user` (tests/integration/api/conftest.py) is a persisted
user that is *not* wired up as the current user; deleting it cascades to
`newsletter_preferences`."""

import uuid

import httpx
from fastapi_users.jwt import generate_jwt
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from api.domains.newsletters.service.preferences import (
    UNSUBSCRIBE_TOKEN_AUDIENCE,
    sign_unsubscribe_token,
    update_newsletter_preference,
)
from api.main import app
from infrastructure.models.newsletter import NewsletterFrequency, NewsletterPreference

UNSUBSCRIBE_URL = "/newsletter/unsubscribe"


async def unsubscribe(token: str, **kwargs) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(UNSUBSCRIBE_URL, params={"token": token}, **kwargs)


async def turn_on_newsletter(user_id: uuid.UUID, db_session) -> None:
    await update_newsletter_preference(
        user_id, NewsletterFrequency.DAILY, 7, None, "Europe/Athens", db_session
    )


async def count_preferences(user_id: uuid.UUID, db_session) -> int:
    stmt = (
        select(func.count())
        .select_from(NewsletterPreference)
        .where(NewsletterPreference.user_id == user_id)
    )
    return (await db_session.execute(stmt)).scalar_one()


async def test_unsubscribe_turns_off_the_newsletter_without_login(
    test_user, db_session
):
    await turn_on_newsletter(test_user.id, db_session)

    response = await unsubscribe(sign_unsubscribe_token(test_user.id))

    assert response.status_code == 200
    assert response.json() == {"unsubscribed": True}
    assert await count_preferences(test_user.id, db_session) == 0


async def test_unsubscribing_twice_still_succeeds(test_user, db_session):
    await turn_on_newsletter(test_user.id, db_session)
    token = sign_unsubscribe_token(test_user.id)

    first = await unsubscribe(token)
    second = await unsubscribe(token)

    assert first.status_code == 200
    assert second.status_code == 200
    assert await count_preferences(test_user.id, db_session) == 0


async def test_unsubscribe_succeeds_when_the_newsletter_was_never_on(
    test_user, db_session
):
    response = await unsubscribe(sign_unsubscribe_token(test_user.id))

    assert response.status_code == 200


async def test_unsubscribe_accepts_an_rfc_8058_one_click_post(test_user, db_session):
    """Gmail and Yahoo POST `List-Unsubscribe=One-Click` as a form body to the
    `List-Unsubscribe` URL; the token stays in the query string."""
    await turn_on_newsletter(test_user.id, db_session)

    response = await unsubscribe(
        sign_unsubscribe_token(test_user.id),
        data={"List-Unsubscribe": "One-Click"},
    )

    assert response.status_code == 200
    assert await count_preferences(test_user.id, db_session) == 0


async def test_unsubscribe_only_affects_the_tokens_user(test_user, db_session):
    await turn_on_newsletter(test_user.id, db_session)

    response = await unsubscribe(sign_unsubscribe_token(uuid.uuid4()))

    assert response.status_code == 200
    assert await count_preferences(test_user.id, db_session) == 1


async def test_unsubscribe_rejects_a_tampered_token(test_user, db_session):
    await turn_on_newsletter(test_user.id, db_session)
    header, payload, signature = sign_unsubscribe_token(test_user.id).split(".")

    response = await unsubscribe(f"{header}.{payload}.{signature[:-2]}xx")

    assert response.status_code == 400
    assert await count_preferences(test_user.id, db_session) == 1


async def test_unsubscribe_rejects_a_token_signed_with_another_secret(
    test_user, db_session
):
    await turn_on_newsletter(test_user.id, db_session)
    token = generate_jwt(
        {"sub": str(test_user.id), "aud": UNSUBSCRIBE_TOKEN_AUDIENCE},
        "some-other-secret-that-is-at-least-32-bytes",
    )

    response = await unsubscribe(token)

    assert response.status_code == 400
    assert await count_preferences(test_user.id, db_session) == 1


async def test_unsubscribe_rejects_garbage():
    response = await unsubscribe("not-a-jwt")

    assert response.status_code == 400


async def test_unsubscribe_requires_a_token():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(UNSUBSCRIBE_URL)

    assert response.status_code == 422
