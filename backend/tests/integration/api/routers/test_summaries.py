"""Integration tests for POST /summaries and GET /summaries/latest
(api/routers/summaries/). Real ASGI app + real Postgres (see
tests/integration/api/conftest.py for `authenticated_user`).
"""

import asyncio
import json
import socket
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch

import httpx
import uvicorn
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update

from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
    select_news_entry_ids_by_external_ids,
)
from api.crud.tags import insert_tag, insert_tag_category, set_news_entry_tag
from api.crud.users import replace_user_tag_preferences
from api.database import engine
from api.main import app
from api.services.pubsub import get_redis_client
from infrastructure.models.news import FeedType
from infrastructure.models.summary import Summary, SummaryKind, SummaryStatus
from infrastructure.models.user import TagPreference


async def complete_summary(db_session, summary_id: str, completed_at: datetime) -> None:
    await db_session.execute(
        update(Summary)
        .where(Summary.id == summary_id)
        .values(status=SummaryStatus.COMPLETED, completed_at=completed_at)
    )
    await db_session.commit()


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


async def test_get_latest_returns_no_summary_and_a_full_quota_for_a_new_user(
    authenticated_user,
):
    response = await get_latest_summary()

    assert response.status_code == 200
    body = response.json()
    assert body["summary"] is None
    assert body["quota"]["can_generate"] is True
    assert body["quota"]["used"] == 0
    assert body["quota"]["limit"] == 10
    reset = datetime.fromisoformat(body["quota"]["resets_at"])
    assert reset.day == 1 and reset.hour == 0 and reset > datetime.now(UTC)


async def test_get_latest_returns_the_users_most_recent_summary(authenticated_user):
    with mock_inngest_send():
        created = await post_summary()

    response = await get_latest_summary()

    assert response.status_code == 200
    assert response.json()["summary"]["id"] == created.json()["id"]
    assert response.json()["summary"]["status"] == "pending"
    assert response.json()["quota"]["used"] == 1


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

    assert response.status_code == 200
    assert response.json()["summary"] is None
    assert response.json()["quota"]["used"] == 0


async def test_get_latest_is_not_stale_immediately_after_completion(
    authenticated_user, db_session
):
    with mock_inngest_send():
        created = await post_summary()
    await complete_summary(db_session, created.json()["id"], datetime.now(UTC))

    response = await get_latest_summary()

    assert response.json()["summary"]["is_stale"] is False
    assert response.json()["summary"]["stale_reasons"] == []


async def test_get_latest_is_stale_from_age_past_six_hours(
    authenticated_user, db_session
):
    with mock_inngest_send():
        created = await post_summary()
    await complete_summary(
        db_session, created.json()["id"], datetime.now(UTC) - timedelta(hours=7)
    )

    response = await get_latest_summary()

    assert response.json()["summary"]["is_stale"] is True
    assert "age" in response.json()["summary"]["stale_reasons"]


async def test_get_latest_is_stale_from_preferences_changed(
    authenticated_user, db_session
):
    with mock_inngest_send():
        created = await post_summary()
    await complete_summary(db_session, created.json()["id"], datetime.now(UTC))

    category = await insert_tag_category("Sports", db_session)
    tag = await insert_tag("Football", category.id, db_session)
    await replace_user_tag_preferences(
        authenticated_user.id, {tag.id: TagPreference.MUTED}, db_session
    )

    response = await get_latest_summary()

    assert response.json()["summary"]["is_stale"] is True
    assert "preferences_changed" in response.json()["summary"]["stale_reasons"]


async def test_get_latest_is_stale_from_new_content(authenticated_user, db_session):
    with mock_inngest_send():
        created = await post_summary()
    window_end = datetime.now(UTC) - timedelta(hours=1)
    await complete_summary(db_session, created.json()["id"], datetime.now(UTC))

    await db_session.execute(
        update(Summary)
        .where(Summary.id == created.json()["id"])
        .values(window_end=window_end)
    )
    await db_session.commit()

    category = await insert_tag_category("Motorsport", db_session)
    tag = await insert_tag("Formula 1", category.id, db_session)
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title=f"Fresh story {i}",
                link=f"https://example.com/fresh-{i}",
                pub_date=datetime.now(UTC) - timedelta(minutes=10),
                external_id=f"fresh-{i}",
            )
            for i in range(3)
        ],
        source.id,
        db_session,
    )
    entry_ids = await select_news_entry_ids_by_external_ids(
        [f"fresh-{i}" for i in range(3)], db_session
    )
    for entry_id in entry_ids:
        await set_news_entry_tag(entry_id, tag.id, db_session)

    response = await get_latest_summary()

    assert response.json()["summary"]["is_stale"] is True
    assert "new_content" in response.json()["summary"]["stale_reasons"]


async def test_get_latest_pending_summary_is_never_stale(authenticated_user):
    with mock_inngest_send():
        await post_summary()

    response = await get_latest_summary()

    assert response.json()["summary"]["is_stale"] is False
    assert response.json()["summary"]["stale_reasons"] == []


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def test_subscribe_returns_401_when_unauthenticated():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/summaries/subscribe")

    assert response.status_code == 401


async def test_subscribe_streams_a_published_message(authenticated_user):
    # httpx.ASGITransport fully drains the ASGI app's coroutine before
    # returning any response at all (see
    # httpx._transports.asgi.ASGITransport.handle_async_request's `await
    # self.app(...)` call), which never happens for /subscribe's
    # intentionally-infinite generator -- so this test runs a real uvicorn
    # server instead. `authenticated_user`'s dependency override
    # (app.dependency_overrides[get_current_user]) still applies, since the
    # live server serves this exact same `app` object.
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    server_task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)

    async def publish_after_a_short_delay() -> None:
        # Gives the endpoint's redis.subscribe() a moment to establish
        # before this publishes -- a message published before the
        # subscription exists would never be delivered.
        await asyncio.sleep(0.3)
        client = get_redis_client()
        await client.publish(
            f"user:{authenticated_user.id}:summaries",
            json.dumps({"summary_id": "summary-1", "status": "completed"}),
        )

    try:
        async with AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
            asyncio.create_task(publish_after_a_short_delay())
            async with client.stream(
                "GET", "/summaries/subscribe", timeout=5
            ) as response:
                assert response.status_code == 200
                async for line in response.aiter_lines():
                    if line.startswith("data:"):
                        payload = json.loads(line.removeprefix("data:").strip())
                        assert payload == {
                            "summary_id": "summary-1",
                            "status": "completed",
                        }
                        break
    finally:
        server.should_exit = True
        await server_task


async def test_subscribe_returns_db_connection_to_the_pool_while_streaming(
    session_cookie,
):
    # Real cookie auth, no override: fastapi-users looks the token up in
    # Postgres. That connection must be back in the pool before the
    # (long-lived) stream starts, or every open stream holds one.
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    server_task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)

    checked_out_before = engine.pool.checkedout()
    try:
        async with (
            AsyncClient(
                base_url=f"http://127.0.0.1:{port}", cookies=session_cookie
            ) as client,
            client.stream("GET", "/summaries/subscribe", timeout=5) as response,
        ):
            assert response.status_code == 200
            assert engine.pool.checkedout() == checked_out_before
            assert response.headers["cache-control"] == "no-cache"
            assert response.headers["x-accel-buffering"] == "no"
    finally:
        server.should_exit = True
        await server_task


async def add_summaries(db_session, user_id, count: int, status: SummaryStatus):
    now = datetime.now(UTC)
    for _ in range(count):
        db_session.add(
            Summary(
                user_id=user_id,
                status=status,
                window_start=now - timedelta(hours=12),
                window_end=now,
            )
        )
    await db_session.commit()


async def test_post_returns_429_once_the_monthly_limit_is_reached(
    authenticated_user, db_session
):
    await add_summaries(db_session, authenticated_user.id, 10, SummaryStatus.COMPLETED)

    with mock_inngest_send():
        response = await post_summary()

    assert response.status_code == 429
    detail = response.json()["detail"]
    assert detail["message"] == "Monthly summary limit reached"
    assert detail["used"] == 10
    assert detail["limit"] == 10
    assert datetime.fromisoformat(detail["resets_at"]) > datetime.now(UTC)


async def test_post_at_the_limit_does_not_insert_a_summary(
    authenticated_user, db_session
):
    await add_summaries(db_session, authenticated_user.id, 10, SummaryStatus.COMPLETED)

    with mock_inngest_send():
        response = await post_summary()

    assert response.status_code == 429
    count = (
        await db_session.execute(
            select(func.count())
            .select_from(Summary)
            .where(Summary.user_id == authenticated_user.id)
        )
    ).scalar_one()
    assert count == 10


async def test_failed_summaries_do_not_count_toward_the_limit(
    authenticated_user, db_session
):
    await add_summaries(db_session, authenticated_user.id, 9, SummaryStatus.COMPLETED)
    await add_summaries(db_session, authenticated_user.id, 5, SummaryStatus.FAILED)

    with mock_inngest_send():
        response = await post_summary()

    assert response.status_code == 202


async def test_post_returns_the_pending_summary_even_at_the_limit(
    authenticated_user, db_session
):
    await add_summaries(db_session, authenticated_user.id, 9, SummaryStatus.COMPLETED)
    with mock_inngest_send():
        first = await post_summary()  # the 10th: pending, uses the last slot
        second = await post_summary()

    assert second.status_code == 202
    assert second.json()["id"] == first.json()["id"]


async def test_get_latest_reports_the_limit_reached(authenticated_user, db_session):
    await add_summaries(db_session, authenticated_user.id, 10, SummaryStatus.COMPLETED)

    response = await get_latest_summary()

    assert response.json()["quota"]["can_generate"] is False
    assert response.json()["quota"]["used"] == 10
    assert response.json()["quota"]["limit"] == 10


async def add_newsletter_summary(
    db_session, user_id, status: SummaryStatus = SummaryStatus.COMPLETED
) -> str:
    now = datetime.now(UTC)
    summary = Summary(
        user_id=user_id,
        kind=SummaryKind.NEWSLETTER,
        status=status,
        window_start=now - timedelta(days=1),
        window_end=now,
        completed_at=now if status == SummaryStatus.COMPLETED else None,
    )
    db_session.add(summary)
    await db_session.commit()
    return summary.id


async def test_get_latest_never_returns_a_newsletter_summary(
    authenticated_user, db_session
):
    await add_newsletter_summary(db_session, authenticated_user.id)

    response = await get_latest_summary()

    assert response.status_code == 200
    assert response.json()["summary"] is None


async def test_newsletter_summaries_do_not_count_toward_the_limit(
    authenticated_user, db_session
):
    await add_summaries(db_session, authenticated_user.id, 9, SummaryStatus.COMPLETED)
    for _ in range(3):
        await add_newsletter_summary(db_session, authenticated_user.id)

    latest = await get_latest_summary()
    with mock_inngest_send():
        created = await post_summary()

    assert latest.json()["quota"]["used"] == 9
    assert created.status_code == 202


async def test_post_is_not_blocked_by_a_pending_newsletter_summary(
    authenticated_user, db_session
):
    newsletter_id = await add_newsletter_summary(
        db_session, authenticated_user.id, SummaryStatus.PENDING
    )

    with mock_inngest_send():
        response = await post_summary()

    assert response.status_code == 202
    assert response.json()["id"] != newsletter_id
