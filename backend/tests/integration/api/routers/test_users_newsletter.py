"""Integration tests for GET/PUT/DELETE /users/me/newsletter
(routers/users_me). Real ASGI app + real Postgres (see
tests/integration/api/conftest.py for `authenticated_user`; deleting the
user there cascades to `newsletter_preferences`)."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from api.main import app
from infrastructure.models.newsletter import NewsletterPreference
from infrastructure.models.user import User

NEWSLETTER_URL = "/users/me/newsletter"

DAILY = {"frequency": "daily", "send_hour": 7, "timezone": "Europe/Athens"}
WEEKLY = {
    "frequency": "weekly",
    "send_hour": 8,
    "weekday": "monday",
    "timezone": "America/New_York",
}


async def get_newsletter() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(NEWSLETTER_URL)


async def put_newsletter(payload: dict) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.put(NEWSLETTER_URL, json=payload)


async def delete_newsletter() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.delete(NEWSLETTER_URL)


async def test_get_returns_401_when_unauthenticated():
    response = await get_newsletter()

    assert response.status_code == 401


async def test_put_returns_401_when_unauthenticated():
    response = await put_newsletter(DAILY)

    assert response.status_code == 401


async def test_get_returns_null_when_the_newsletter_is_off(authenticated_user):
    response = await get_newsletter()

    assert response.status_code == 200
    assert response.json() is None


async def test_put_daily_saves_and_returns_the_next_send(authenticated_user):
    before = datetime.now(UTC)

    response = await put_newsletter(DAILY)

    assert response.status_code == 200
    body = response.json()
    assert body["frequency"] == "daily"
    assert body["send_hour"] == 7
    assert body["weekday"] is None
    assert body["timezone"] == "Europe/Athens"
    next_send_at = datetime.fromisoformat(body["next_send_at"])
    assert next_send_at > before
    local = next_send_at.astimezone(ZoneInfo("Europe/Athens"))
    assert (local.hour, local.minute) == (7, 0)


async def test_put_weekly_lands_on_the_chosen_local_weekday(authenticated_user):
    response = await put_newsletter(WEEKLY)

    assert response.status_code == 200
    body = response.json()
    assert body["weekday"] == "monday"
    local = datetime.fromisoformat(body["next_send_at"]).astimezone(
        ZoneInfo("America/New_York")
    )
    assert local.strftime("%A") == "Monday"
    assert (local.hour, local.minute) == (8, 0)


async def test_get_returns_the_saved_preference(authenticated_user):
    saved = await put_newsletter(DAILY)

    response = await get_newsletter()

    assert response.status_code == 200
    assert response.json() == saved.json()


async def test_put_again_replaces_the_preference(authenticated_user, db_session):
    await put_newsletter(DAILY)

    response = await put_newsletter(WEEKLY)

    assert response.status_code == 200
    assert response.json()["frequency"] == "weekly"
    count = (
        await db_session.execute(
            select(func.count())
            .select_from(NewsletterPreference)
            .where(NewsletterPreference.user_id == authenticated_user.id)
        )
    ).scalar_one()
    assert count == 1


async def test_put_does_not_mark_preferences_as_updated(authenticated_user, db_session):
    """`preferences_updated_at` records feed preference changes; the
    newsletter doesn't change the feed, so it must not bump it.

    Selects the column (not the entity) so the value is read fresh from the
    database rather than from the session's identity map."""
    user_id = authenticated_user.id
    stmt = select(User.preferences_updated_at).where(User.id == user_id)
    before = (await db_session.execute(stmt)).scalar_one()

    await put_newsletter(DAILY)

    after = (await db_session.execute(stmt)).scalar_one()
    assert after == before


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({**DAILY, "timezone": "Mars/Olympus_Mons"}, id="unknown-timezone"),
        pytest.param({**DAILY, "timezone": ""}, id="empty-timezone"),
        pytest.param({**DAILY, "send_hour": 24}, id="hour-too-high"),
        pytest.param({**DAILY, "send_hour": -1}, id="hour-too-low"),
        pytest.param({**DAILY, "weekday": "wednesday"}, id="daily-with-weekday"),
        pytest.param(
            {"frequency": "weekly", "send_hour": 8, "timezone": "UTC"},
            id="weekly-without-weekday",
        ),
        pytest.param({**WEEKLY, "weekday": "funday"}, id="unknown-weekday"),
        pytest.param({**WEEKLY, "weekday": 0}, id="numeric-weekday"),
        pytest.param({**DAILY, "frequency": "monthly"}, id="unknown-frequency"),
    ],
)
async def test_put_rejects_invalid_preferences(authenticated_user, payload):
    response = await put_newsletter(payload)

    assert response.status_code == 422
    assert (await get_newsletter()).json() is None


async def test_delete_turns_the_newsletter_off(authenticated_user):
    await put_newsletter(DAILY)

    response = await delete_newsletter()

    assert response.status_code == 204
    assert (await get_newsletter()).json() is None


async def test_delete_is_idempotent(authenticated_user):
    first = await delete_newsletter()
    second = await delete_newsletter()

    assert first.status_code == 204
    assert second.status_code == 204
