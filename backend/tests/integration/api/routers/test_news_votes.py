"""Integration tests for `POST` / `DELETE /news/{news_entry_id}/vote`
(routers/news).

Real ASGI app + real Postgres (see tests/integration/api/conftest.py for the
`authenticated_user` fixture). Covers auth, the switch-vote path, the
same-vote 400, the unknown-entry 404, and clearing a vote -- behaviour that
spans router, service, crud, and the `votes` unique constraint.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock, patch

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
    select_news_entry_ids_by_external_ids,
)
from api.main import app
from infrastructure.models.news import FeedType


async def post_vote(entry_id: str, vote_type: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            f"/news/{entry_id}/vote", json={"vote_type": vote_type}
        )


async def delete_vote(entry_id: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.delete(f"/news/{entry_id}/vote")


@pytest.fixture
async def entry_id(db_session) -> str:
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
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
    await insert_news_entries([item], source.id, db_session)
    [created_id] = await select_news_entry_ids_by_external_ids(["ext-1"], db_session)
    return created_id


@pytest.fixture(autouse=True)
def mock_inngest_client():
    """`cast_vote`/`remove_vote` now send a `news/user-feed.invalidated`
    event on every call -- mock it for every test in this file so none of
    them attempt a real network call to Inngest."""
    mock_client = Mock()
    mock_client.send = AsyncMock(return_value=["event-id"])
    with patch("api.services.votes.get_inngest_client", return_value=mock_client):
        yield mock_client


async def test_returns_401_when_unauthenticated(entry_id):
    response = await post_vote(entry_id, "upvote")
    assert response.status_code == 401


async def test_casts_an_upvote(authenticated_user, entry_id):
    response = await post_vote(entry_id, "upvote")

    assert response.status_code == 201
    assert response.json() == {"news_entry_id": entry_id, "vote_type": "upvote"}


async def test_switches_from_upvote_to_downvote(authenticated_user, entry_id):
    await post_vote(entry_id, "upvote")

    response = await post_vote(entry_id, "downvote")

    assert response.status_code == 201
    assert response.json()["vote_type"] == "downvote"


async def test_rejects_repeating_the_same_vote_with_400(authenticated_user, entry_id):
    await post_vote(entry_id, "upvote")

    response = await post_vote(entry_id, "upvote")

    assert response.status_code == 400


async def test_returns_404_for_unknown_news_entry(authenticated_user):
    response = await post_vote("00000000-0000-0000-0000-000000000000", "upvote")

    assert response.status_code == 404


async def test_rejects_invalid_vote_type_with_422(authenticated_user, entry_id):
    response = await post_vote(entry_id, "sideways")

    assert response.status_code == 422


async def test_delete_clears_an_existing_vote(authenticated_user, entry_id):
    await post_vote(entry_id, "upvote")

    response = await delete_vote(entry_id)

    assert response.status_code == 204
    # the row is gone: re-casting the same upvote now succeeds instead of
    # hitting the "already cast" 400.
    recast = await post_vote(entry_id, "upvote")
    assert recast.status_code == 201


async def test_delete_is_idempotent_when_no_vote_exists(authenticated_user, entry_id):
    response = await delete_vote(entry_id)

    assert response.status_code == 204


async def test_delete_returns_401_when_unauthenticated(entry_id):
    response = await delete_vote(entry_id)

    assert response.status_code == 401


async def test_delete_returns_404_for_unknown_news_entry(authenticated_user):
    response = await delete_vote("00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404
