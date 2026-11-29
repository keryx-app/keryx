"""Integration tests for the story bookmark endpoints (routers/stories):
`GET /stories/bookmarks`, `POST` / `DELETE /stories/{id}/bookmarks` and
`POST /stories/{id}/bookmarks/seen`. Real ASGI app and Postgres."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from api.domains.stories.crud.bookmarks import (
    insert_story_bookmark,
    select_story_bookmark,
    update_story_bookmark_seen,
)
from api.domains.stories.crud.updates import (
    insert_update_into_story,
    update_story_title,
)
from api.main import app
from tests.integration.api.story_helpers import StoryWorld


async def call(method: str, path: str, **kwargs) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.request(method, path, **kwargs)


@pytest.fixture
async def stories(db_session):
    """`talks`: a titled two-update story, latest article 2 h ago.
    `summit`: a one-article story, 30 h ago."""
    world = StoryWorld(db_session)
    tag = await world.tag("Bookmark Politics")
    opened = await world.entry(tag, source="A", title="Talks open", hours_old=50)
    stalled = await world.entry(tag, source="B", title="Talks stall", hours_old=2)
    talks = await world.group("Talks open", tag, [opened])
    await insert_update_into_story(talks, "Talks stall", tag, [stalled], db_session)
    await update_story_title(talks, "Ceasefire talks", db_session)
    summit = await world.entry(tag, source="C", title="Summit called", hours_old=30)
    return {"talks": talks, "summit": summit}


async def test_every_endpoint_needs_a_signed_in_reader(stories):
    story = stories["talks"]
    for method, path in [
        ("GET", "/stories/bookmarks"),
        ("POST", f"/stories/{story}/bookmarks"),
        ("DELETE", f"/stories/{story}/bookmarks"),
        ("POST", f"/stories/{story}/bookmarks/seen"),
    ]:
        assert (await call(method, path)).status_code == 401, (method, path)


async def test_saving_a_story_twice_keeps_one_bookmark(
    authenticated_user, db_session, stories
):
    first = await call("POST", f"/stories/{stories['talks']}/bookmarks")
    second = await call("POST", f"/stories/{stories['talks']}/bookmarks")

    assert first.status_code == second.status_code == 201
    assert first.json() == {"story_id": stories["talks"]}
    listing = (await call("GET", "/stories/bookmarks")).json()
    assert listing["pagination"]["total"] == 1


async def test_unsaving_is_idempotent(authenticated_user, db_session, stories):
    user_id = authenticated_user.id
    await insert_story_bookmark(user_id, stories["talks"], db_session)

    first = await call("DELETE", f"/stories/{stories['talks']}/bookmarks")
    second = await call("DELETE", f"/stories/{stories['talks']}/bookmarks")

    assert first.status_code == second.status_code == 204
    db_session.expire_all()
    assert await select_story_bookmark(user_id, stories["talks"], db_session) is None


async def test_an_unknown_story_is_404(authenticated_user, stories):
    for method, path in [
        ("POST", "/stories/missing/bookmarks"),
        ("DELETE", "/stories/missing/bookmarks"),
        ("POST", "/stories/missing/bookmarks/seen"),
    ]:
        assert (await call(method, path)).status_code == 404, (method, path)


async def test_lists_saved_stories_most_recently_active_first(
    authenticated_user, db_session, stories
):
    await insert_story_bookmark(authenticated_user.id, stories["summit"], db_session)
    await insert_story_bookmark(authenticated_user.id, stories["talks"], db_session)
    # Opened before the talks stalled, so that update is new.
    three_hours_ago = datetime.now(UTC) - timedelta(hours=3)
    await update_story_bookmark_seen(
        authenticated_user.id, stories["talks"], three_hours_ago, db_session
    )

    response = await call("GET", "/stories/bookmarks", params={"limit": 10})

    assert response.status_code == 200
    body = response.json()
    assert body["pagination"] == {"total": 2, "limit": 10, "offset": 0}
    assert [
        (i["id"], i["title"], i["latest_headline"], i["update_count"])
        for i in body["items"]
    ] == [
        (stories["talks"], "Ceasefire talks", "Talks stall", 2),
        (stories["summit"], "Summit called", "Summit called", 1),
    ]
    assert [i["has_new_update"] for i in body["items"]] == [True, False]
    assert set(body["items"][0]) == {
        "id",
        "title",
        "latest_headline",
        "update_count",
        "latest_entry_at",
        "saved_at",
        "has_new_update",
    }


async def test_opening_a_saved_story_clears_its_new_update(
    authenticated_user, db_session, stories
):
    await insert_story_bookmark(authenticated_user.id, stories["talks"], db_session)
    await update_story_bookmark_seen(
        authenticated_user.id,
        stories["talks"],
        datetime.now(UTC) - timedelta(hours=3),
        db_session,
    )

    response = await call("POST", f"/stories/{stories['talks']}/bookmarks/seen")

    assert response.status_code == 204
    [item] = (await call("GET", "/stories/bookmarks")).json()["items"]
    assert item["has_new_update"] is False


async def test_marking_an_unsaved_story_seen_saves_nothing(authenticated_user, stories):
    response = await call("POST", f"/stories/{stories['talks']}/bookmarks/seen")

    assert response.status_code == 204
    listing = (await call("GET", "/stories/bookmarks")).json()
    assert listing["pagination"]["total"] == 0
