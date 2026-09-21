"""Integration tests for POST /summaries and GET /summaries/latest
(api/routers/summaries/). Real ASGI app + real Postgres (see
tests/integration/api/conftest.py for `authenticated_user`).
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock, patch

import httpx
from httpx import ASGITransport, AsyncClient

from api.main import app
from infrastructure.models.summary import Summary, SummaryStatus


def mock_inngest_send():
    """Patch the Inngest client used by trigger_summary_generation so tests
    never make a real network call to Inngest's event API -- same pattern
    as tests/integration/api/routers/test_ingest.py's mock_inngest_send."""
    mock_client = Mock()
    mock_client.send = AsyncMock(return_value=["event-id"])
    return patch("api.services.summaries.get_inngest_client", return_value=mock_client)


async def post_summary() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/summaries")


async def test_post_returns_401_when_unauthenticated():
    with mock_inngest_send():
        response = await post_summary()

    assert response.status_code == 401


async def test_post_creates_a_pending_summary(authenticated_user):
    with mock_inngest_send():
        response = await post_summary()

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "pending"
    assert body["topics"] == []
    assert body["is_stale"] is False
    assert body["stale_reasons"] == []


async def test_post_persists_the_summary_row(authenticated_user, db_session):
    with mock_inngest_send():
        response = await post_summary()

    summary_id = response.json()["id"]
    from sqlalchemy import select

    result = await db_session.execute(select(Summary).where(Summary.id == summary_id))
    row = result.scalar_one()
    assert row.user_id == authenticated_user.id
    assert row.status == SummaryStatus.PENDING


async def test_post_sets_the_users_last_seen_at(authenticated_user, db_session):
    assert authenticated_user.last_seen_at is None

    before = datetime.now(UTC)
    with mock_inngest_send():
        await post_summary()
    after = datetime.now(UTC)

    await db_session.refresh(authenticated_user)
    assert authenticated_user.last_seen_at is not None
    assert before <= authenticated_user.last_seen_at <= after


async def test_post_sends_the_summary_requested_event(authenticated_user):
    mock_client = Mock()
    mock_client.send = AsyncMock(return_value=["event-id"])

    with patch("api.services.summaries.get_inngest_client", return_value=mock_client):
        response = await post_summary()

    mock_client.send.assert_awaited_once()
    [sent_event] = mock_client.send.call_args.args
    assert sent_event.name == "summary/requested"
    assert sent_event.data["summary_id"] == response.json()["id"]
    assert sent_event.data["user_id"] == str(authenticated_user.id)
    assert sent_event.data["topics"] == []


async def test_post_returns_the_existing_pending_summary_without_duplicating(
    authenticated_user,
):
    with (
        mock_inngest_send() as _p,
        patch("api.services.summaries.get_inngest_client") as mock_get_client,
    ):
        mock_client = Mock()
        mock_client.send = AsyncMock(return_value=["event-id"])
        mock_get_client.return_value = mock_client

        first = await post_summary()
        second = await post_summary()

    assert first.json()["id"] == second.json()["id"]
    mock_client.send.assert_awaited_once()


async def test_post_succeeds_even_when_inngest_send_fails(authenticated_user):
    mock_client = Mock()
    mock_client.send = AsyncMock(side_effect=httpx.ConnectError("connection refused"))

    with patch("api.services.summaries.get_inngest_client", return_value=mock_client):
        response = await post_summary()

    assert response.status_code == 202
    assert response.json()["status"] == "pending"


async def get_latest_summary() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/summaries/latest")


async def test_get_latest_returns_401_when_unauthenticated():
    response = await get_latest_summary()
    assert response.status_code == 401


async def test_get_latest_returns_404_when_no_summary_exists(authenticated_user):
    response = await get_latest_summary()
    assert response.status_code == 404


async def test_get_latest_returns_the_users_most_recent_summary(authenticated_user):
    with mock_inngest_send():
        created = await post_summary()

    response = await get_latest_summary()

    assert response.status_code == 200
    assert response.json()["id"] == created.json()["id"]
    assert response.json()["status"] == "pending"


async def test_get_latest_only_returns_the_callers_own_summary(
    authenticated_user, superuser, db_session
):
    other_users_summary = Summary(
        user_id=superuser.id,
        window_start=datetime(2026, 9, 20, 0, 0, tzinfo=UTC),
        window_end=datetime(2026, 9, 20, 12, 0, tzinfo=UTC),
    )
    db_session.add(other_users_summary)
    await db_session.commit()

    response = await get_latest_summary()

    assert response.status_code == 404
