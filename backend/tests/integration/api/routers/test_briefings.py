"""Integration tests for `GET /briefings/current` and
`POST /briefings/{id}/open` (routers/briefings). Real ASGI app and real
Postgres."""

import asyncio
import contextlib
import json
import socket
from datetime import UTC, datetime

import httpx
import pytest
import uvicorn
from httpx import ASGITransport, AsyncClient

from api.crud.stories import merge_stories, update_story_title
from api.crud.story_texts import upsert_story_text
from api.crud.users import replace_user_tag_preferences
from api.database import engine
from api.dependencies import get_current_user
from api.main import app
from api.services.pubsub import publish_user_event
from infrastructure.models.user import TagPreference, User
from tests.integration.api.briefing_helpers import BriefingWorld, candidate_row


async def get_current() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/briefings/current")


async def post_open(briefing_id: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(f"/briefings/{briefing_id}/open")


@pytest.fixture
async def stories(db_session, test_user):
    world = BriefingWorld(db_session)
    politics = await world.tag("Briefing Politics")
    await replace_user_tag_preferences(
        test_user.id, {politics: TagPreference.PRIORITY}, db_session
    )
    # a is newer than b, so a's publisher is listed first.
    a = await world.entry(politics, source="Source A", title="First take", hours_old=1)
    b = await world.entry(
        politics, source="Source B", title="Second take", hours_old=2, paywalled=True
    )
    group = await world.group("Election called", politics, [a, b])
    await world.candidates(
        [candidate_row(group, politics, publishers=2, importance=1.0)]
    )
    return {"group": group, "a": a, "b": b, "world": world, "politics": politics}


async def test_get_current_marks_an_item_that_is_part_of_a_bigger_story(
    authenticated_user, stories, db_session
):
    world, politics = stories["world"], stories["politics"]
    old = await world.entry(politics, source="Source C", title="Old", hours_old=50)
    earlier = await world.group("Parliament dissolved", politics, [old])
    await merge_stories(earlier, [stories["group"]], db_session)
    await update_story_title(earlier, "Snap election", db_session)

    response = await get_current()

    [item] = response.json()["items"]
    assert item["story"]["id"] == earlier
    assert item["story"]["title"] == "Snap election"
    assert item["story"]["update_count"] == 2
    [update] = item["story"]["earlier_updates"]
    assert update["id"] == earlier
    assert update["headline"] == "Parliament dissolved"


async def test_get_current_leaves_a_single_update_story_unmarked(
    authenticated_user, stories
):
    response = await get_current()

    [item] = response.json()["items"]
    assert item["story"] is None


async def test_get_current_returns_401_when_unauthenticated():
    response = await get_current()
    assert response.status_code == 401


async def test_get_current_returns_404_when_there_is_no_briefing_and_the_rebuild_fails(
    authenticated_user, monkeypatch
):
    async def boom(*args, **kwargs):
        raise RuntimeError("rebuild failed")

    monkeypatch.setattr("api.services.briefings.rebuild_briefing_draft", boom)

    response = await get_current()

    assert response.status_code == 404


async def test_open_returns_401_when_unauthenticated():
    response = await post_open("anything")
    assert response.status_code == 401


async def test_get_current_returns_the_hydrated_briefing(authenticated_user, stories):
    response = await get_current()

    assert response.status_code == 200
    body = response.json()
    assert body["opened_at"] is None
    assert body["new_count"] == 0
    assert body["remaining_count"] == 0
    [item] = body["items"]
    assert item["candidate_id"] == stories["group"]
    assert item["tier"] == "lead"
    assert item["headline"] == "Election called"
    assert item["summary"] is None
    assert item["summary_pending"] is True
    assert item["position"] == 1
    assert item["tags"] == [{"id": item["tags"][0]["id"], "title": "Briefing Politics"}]
    assert item["regions"] == []
    assert item["publishers"] == ["Source A", "Source B"]
    assert item["publisher_count"] == 2
    assert {a["id"] for a in item["articles"]} == {stories["a"], stories["b"]}
    assert item["representative_entry_id"] == stories["a"]
    assert item["is_paywalled"] is False
    assert item["bookmarked"] is False
    assert item["is_new"] is True
    assert item["why"]
    assert item["matched"]["tags"] == ["Briefing Politics"]
    assert item["new_article_count"] is None
    assert "vote" not in item


async def test_open_marks_the_briefing_opened_and_is_idempotent(
    authenticated_user, stories
):
    briefing_id = (await get_current()).json()["id"]

    first = await post_open(briefing_id)
    second = await post_open(briefing_id)

    assert first.status_code == 200
    assert first.json()["id"] == briefing_id
    assert first.json()["opened_at"] is not None
    assert second.json()["opened_at"] == first.json()["opened_at"]
    assert (await get_current()).json()["opened_at"] == first.json()["opened_at"]


async def test_open_returns_404_for_someone_elses_briefing(
    db_session, authenticated_user, stories
):
    briefing_id = (await get_current()).json()["id"]
    other = User(email="other@example.com", hashed_password="x", is_active=True)
    db_session.add(other)
    await db_session.commit()
    app.dependency_overrides[get_current_user] = lambda: other
    try:
        response = await post_open(briefing_id)
    finally:
        app.dependency_overrides[get_current_user] = lambda: authenticated_user

    assert response.status_code == 404


async def test_open_returns_404_for_an_unknown_briefing(authenticated_user):
    response = await post_open("no-such-briefing")
    assert response.status_code == 404


async def test_get_current_returns_the_generated_text(
    authenticated_user, stories, db_session
):
    await upsert_story_text(
        stories["group"],
        "Snap election called for March",
        "The prime minister called an early vote.",
        datetime.now(UTC),
        db_session,
        replace_headline=True,
    )

    response = await get_current()

    [item] = response.json()["items"]
    assert item["headline"] == "Snap election called for March"
    assert item["summary"] == "The prime minister called an early vote."
    assert item["summary_pending"] is False


async def test_get_current_asks_for_text_for_the_rebuilt_draft(
    authenticated_user, stories, story_texts_inngest_client
):
    response = await get_current()

    assert response.status_code == 200
    [event] = story_texts_inngest_client.send.await_args.args
    assert event.name == "briefing/stories.selected"
    assert event.data["item_ids"] == [stories["group"]]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def test_subscribe_returns_401_when_unauthenticated():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/briefings/subscribe")

    assert response.status_code == 401


async def test_subscribe_streams_briefing_updated(authenticated_user):
    # A real server, because httpx's ASGITransport waits for the whole
    # (infinite) response. Same approach as test_summaries.py.
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    server_task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)

    async def publish_soon() -> None:
        # Give the endpoint time to subscribe first.
        await asyncio.sleep(0.3)
        await publish_user_event(
            authenticated_user.id, "briefing.updated", {"item_ids": ["story-1"]}
        )

    publish_task = None
    try:
        async with AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
            publish_task = asyncio.create_task(publish_soon())
            async with client.stream(
                "GET", "/briefings/subscribe", timeout=5
            ) as response:
                assert response.status_code == 200
                event = None
                async for line in response.aiter_lines():
                    if line.startswith("event:"):
                        event = line.removeprefix("event:").strip()
                    if line.startswith("data:"):
                        assert event == "briefing.updated"
                        assert json.loads(line.removeprefix("data:")) == {
                            "item_ids": ["story-1"]
                        }
                        break
    finally:
        if publish_task is not None:
            publish_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await publish_task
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
            client.stream("GET", "/briefings/subscribe", timeout=5) as response,
        ):
            assert response.status_code == 200
            assert engine.pool.checkedout() == checked_out_before
            assert response.headers["cache-control"] == "no-cache"
            assert response.headers["x-accel-buffering"] == "no"
    finally:
        server.should_exit = True
        await server_task


def test_briefing_items_carry_no_entities():
    schemas = app.openapi()["components"]["schemas"]

    for name in ("BriefingItemOut", "BriefingArticleOut"):
        assert "entities" not in schemas[name]["properties"]
