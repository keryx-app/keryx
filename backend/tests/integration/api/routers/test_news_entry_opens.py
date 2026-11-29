"""Integration tests for `POST /news/{news_entry_id}/opens` (routers/news).

Real ASGI app + real Postgres (see tests/integration/api/conftest.py for the
`authenticated_user` fixture). Covers auth, recording with the source, the
once-a-day rule, the unknown-entry 404 and the source 422.
"""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from api.domains.engagement.crud.reader_events import insert_entry_open
from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.main import app
from infrastructure.models.news import FeedType
from infrastructure.models.user import ReaderEvent, ReaderEventKind, ReaderEventSource

UNKNOWN_ID = "00000000-0000-0000-0000-000000000000"


async def post_open(entry_id: str, body: dict | None) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(f"/news/{entry_id}/opens", json=body)


@pytest.fixture
async def entry_id(db_session) -> str:
    news_source = await insert_news_source("Test Source", False, db_session)
    feed = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    item = NewsItem(
        title="A News Title",
        link="https://example.com/a",
        pub_date=datetime(2024, 1, 1, tzinfo=UTC),
        external_id="ext-1",
    )
    await insert_news_entries([item], feed.id, db_session)
    [created_id] = await select_news_entry_ids_by_external_ids(["ext-1"], db_session)
    return created_id


async def _events(db_session) -> list[ReaderEvent]:
    result = await db_session.execute(
        select(ReaderEvent).order_by(ReaderEvent.occurred_at)
    )
    return list(result.scalars().all())


async def test_returns_401_when_unauthenticated(db_session, entry_id):
    response = await post_open(entry_id, {"source": "feed"})

    assert response.status_code == 401
    assert await _events(db_session) == []


async def test_records_an_open_with_its_source(
    db_session, authenticated_user, entry_id
):
    response = await post_open(entry_id, {"source": "bookmarks"})

    assert response.status_code == 204
    assert response.content == b""
    [event] = await _events(db_session)
    assert event.user_id == authenticated_user.id
    assert event.kind == ReaderEventKind.OPEN
    assert event.source == ReaderEventSource.BOOKMARKS
    assert event.entry_id == entry_id
    assert event.occurred_at.date() == datetime.now(UTC).date()


async def test_a_second_open_the_same_day_is_ignored_and_keeps_the_first_source(
    db_session, authenticated_user, entry_id
):
    first = await post_open(entry_id, {"source": "feed"})
    second = await post_open(entry_id, {"source": "briefing"})

    assert (first.status_code, second.status_code) == (204, 204)
    [event] = await _events(db_session)
    assert event.source == ReaderEventSource.FEED


async def test_an_open_yesterday_does_not_stop_todays_open(
    db_session, authenticated_user, entry_id
):
    await insert_entry_open(
        authenticated_user.id,
        entry_id,
        ReaderEventSource.FEED,
        datetime.now(UTC) - timedelta(days=1),
        db_session,
    )

    response = await post_open(entry_id, {"source": "feed"})

    assert response.status_code == 204
    assert len(await _events(db_session)) == 2


async def test_returns_404_for_an_unknown_news_entry(authenticated_user):
    response = await post_open(UNKNOWN_ID, {"source": "feed"})

    assert response.status_code == 404
    assert response.json() == {"detail": f"News entry not found: {UNKNOWN_ID}"}


async def test_returns_422_for_an_unknown_source(
    db_session, authenticated_user, entry_id
):
    response = await post_open(entry_id, {"source": "sidebar"})

    assert response.status_code == 422
    assert await _events(db_session) == []


async def test_returns_422_without_a_source(authenticated_user, entry_id):
    response = await post_open(entry_id, {})

    assert response.status_code == 422
