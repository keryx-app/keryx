"""Integration tests for `GET /top-stories/subscribe` (KER-236): SSE on the
shared Top stories channel, against a real server and Redis."""

import asyncio
import contextlib
import json
import socket

import uvicorn
from httpx import ASGITransport, AsyncClient

from api.domains.stories.service.events import story_events, top_stories_events
from api.main import app


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def test_subscribe_returns_401_when_unauthenticated():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/top-stories/subscribe")

    assert response.status_code == 401


async def test_subscribe_streams_top_stories_updated(authenticated_user):
    # A real server, because httpx's ASGITransport waits for the whole
    # (infinite) response. Same approach as test_story_events.py.
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    server_task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)

    async def publish_soon() -> None:
        # Give the endpoint time to subscribe first. A story's own event
        # must not come through.
        await asyncio.sleep(0.3)
        await story_events("story-1").publish("story.updated", {"update_ids": ["x"]})
        await top_stories_events.publish("top_stories.updated", {"update_ids": ["u"]})

    publish_task = None
    try:
        async with AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
            publish_task = asyncio.create_task(publish_soon())
            async with client.stream(
                "GET", "/top-stories/subscribe", timeout=5
            ) as response:
                assert response.status_code == 200
                assert response.headers["content-type"].startswith("text/event-stream")
                event = None
                async for line in response.aiter_lines():
                    if line.startswith("event:"):
                        event = line.removeprefix("event:").strip()
                    if line.startswith("data:"):
                        assert event == "top_stories.updated"
                        assert json.loads(line.removeprefix("data:")) == {
                            "update_ids": ["u"]
                        }
                        break
    finally:
        if publish_task is not None:
            publish_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await publish_task
        server.should_exit = True
        await server_task
