"""Integration tests for `POST /admin/stories/resplit` (routers/admin/stories).
The Inngest send is mocked."""

from unittest.mock import AsyncMock, patch

import httpx
from httpx import ASGITransport, AsyncClient

from api.main import app

ADMIN_API_KEY = "test-admin-api-key"
URL = "/admin/stories/resplit"


async def post_resplit(headers: dict | None = None) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(URL, headers=headers or {})


async def test_returns_401_without_the_admin_key(db_session):
    send = AsyncMock()
    with patch("api.services.story_resplit.get_inngest_client") as client:
        client.return_value.send = send
        response = await post_resplit()

    assert response.status_code == 401
    send.assert_not_awaited()


async def test_starts_the_resplit_job(db_session):
    send = AsyncMock()
    with patch("api.services.story_resplit.get_inngest_client") as client:
        client.return_value.send = send
        response = await post_resplit({"X-API-Key": ADMIN_API_KEY})

    assert response.status_code == 202
    [event] = send.await_args.args
    assert event.name == "stories/resplit.requested"


async def test_returns_503_when_the_job_cannot_be_started(db_session):
    send = AsyncMock(side_effect=RuntimeError("inngest down"))
    with patch("api.services.story_resplit.get_inngest_client") as client:
        client.return_value.send = send
        response = await post_resplit({"X-API-Key": ADMIN_API_KEY})

    assert response.status_code == 503
