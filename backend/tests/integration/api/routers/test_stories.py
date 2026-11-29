"""Integration tests for `POST /stories/{item_id}/expands` (routers/stories).

Real ASGI app + real Postgres (see tests/integration/api/conftest.py for the
`authenticated_user` fixture). A story id is a story update id: a shared
update, or a standalone article's own update; both are covered. Also covers
auth, the once-a-day rule, the unknown-story 404 and the source 422.
"""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from api.domains.engagement.crud.reader_events import insert_story_expand
from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.stories.crud.updates import (
    insert_story_update,
    upsert_standalone_story_update,
)
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from api.main import app
from infrastructure.models.news import FeedType
from infrastructure.models.user import ReaderEvent, ReaderEventKind, ReaderEventSource

UNKNOWN_ID = "00000000-0000-0000-0000-000000000000"


async def post_expand(item_id: str, body: dict | None) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(f"/stories/{item_id}/expands", json=body)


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


@pytest.fixture
async def group_id(db_session, entry_id) -> str:
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    return await insert_story_update("A story", tag.id, [entry_id], db_session)


@pytest.fixture
async def standalone_id(db_session, entry_id) -> str:
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    await set_news_entry_tag(entry_id, tag.id, db_session)
    await upsert_standalone_story_update(entry_id, tag.id, db_session)
    return entry_id


async def _events(db_session) -> list[ReaderEvent]:
    result = await db_session.execute(
        select(ReaderEvent).order_by(ReaderEvent.occurred_at)
    )
    return list(result.scalars().all())


async def test_returns_401_when_unauthenticated(db_session, group_id):
    response = await post_expand(group_id, {"source": "briefing"})

    assert response.status_code == 401
    assert await _events(db_session) == []


async def test_records_an_expand_of_a_shared_update(
    db_session, authenticated_user, group_id
):
    response = await post_expand(group_id, {"source": "briefing"})

    assert response.status_code == 204
    assert response.content == b""
    [event] = await _events(db_session)
    assert event.user_id == authenticated_user.id
    assert event.kind == ReaderEventKind.EXPAND
    assert event.source == ReaderEventSource.BRIEFING
    assert event.story_update_id == group_id
    assert event.entry_id is None


async def test_records_an_expand_of_a_standalone_entry(
    db_session, authenticated_user, standalone_id
):
    response = await post_expand(standalone_id, {"source": "top_stories"})

    assert response.status_code == 204
    [event] = await _events(db_session)
    assert event.story_update_id == standalone_id
    assert event.source == ReaderEventSource.TOP_STORIES


async def test_a_second_expand_the_same_day_is_ignored_and_keeps_the_first_source(
    db_session, authenticated_user, group_id
):
    first = await post_expand(group_id, {"source": "briefing"})
    second = await post_expand(group_id, {"source": "feed"})

    assert (first.status_code, second.status_code) == (204, 204)
    [event] = await _events(db_session)
    assert event.source == ReaderEventSource.BRIEFING


async def test_an_expand_yesterday_does_not_stop_todays_expand(
    db_session, authenticated_user, group_id
):
    await insert_story_expand(
        authenticated_user.id,
        group_id,
        ReaderEventSource.BRIEFING,
        datetime.now(UTC) - timedelta(days=1),
        db_session,
    )

    response = await post_expand(group_id, {"source": "briefing"})

    assert response.status_code == 204
    assert len(await _events(db_session)) == 2


async def test_returns_404_for_an_unknown_story(authenticated_user):
    response = await post_expand(UNKNOWN_ID, {"source": "briefing"})

    assert response.status_code == 404
    assert response.json() == {"detail": f"Story not found: {UNKNOWN_ID}"}


async def test_returns_422_for_an_unknown_source(
    db_session, authenticated_user, group_id
):
    response = await post_expand(group_id, {"source": "sidebar"})

    assert response.status_code == 422
    assert await _events(db_session) == []


async def test_returns_422_without_a_source(authenticated_user, group_id):
    response = await post_expand(group_id, {})

    assert response.status_code == 422
