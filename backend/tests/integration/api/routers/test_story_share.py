"""Integration tests for `GET /s/{story_id}` (routers/share): a story's share
page with link-preview tags. Real ASGI app and Postgres."""

from datetime import UTC, datetime

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from api.domains.stories.crud.overview import update_story_overview
from api.domains.stories.crud.texts import upsert_story_text
from api.domains.stories.crud.updates import merge_stories, update_story_title
from api.main import app
from api.platform.settings import get_email_settings
from tests.integration.api.story_helpers import StoryWorld


async def get_share_page(story_id: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(f"/s/{story_id}")


@pytest.fixture
async def strike(db_session):
    """A two-update story from three publishers, plus a lone story."""
    world = StoryWorld(db_session)
    tag = await world.tag("Share Page Politics")
    shutdown_a = await world.entry(tag, source="AP", title="Metro shut", hours_old=100)
    shutdown_b = await world.entry(
        tag, source="BBC", title="Metro closed", hours_old=99
    )
    deal = await world.entry(tag, source="Reuters", title="Deal reached", hours_old=3)
    first = await world.group("Strike shuts the metro", tag, [shutdown_a, shutdown_b])
    second = await world.group("Unions accept a deal", tag, [deal])
    await merge_stories(first, [second], db_session)
    await update_story_title(first, "Lisbon transit strike", db_session)
    lone = await world.entry(tag, source="AP", title="Low-emission zone approved")
    return {"story": first, "updates": [first, second], "lone": lone}


async def test_serves_the_preview_tags_without_signing_in(db_session, strike):
    frontend = get_email_settings().frontend_url.rstrip("/")

    response = await get_share_page(strike["story"])

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["cache-control"] == "public, max-age=300"
    html = response.text
    assert '<meta property="og:title" content="Lisbon transit strike">' in html
    assert (
        '<meta property="og:description" '
        'content="Unions accept a deal · 2 updates from 3 sources">'
    ) in html
    assert f'content="{frontend}/s/{strike["story"]}"' in html
    assert f'window.location.replace("/stories/{strike["story"]}")' in html


async def test_describes_the_newest_update_by_its_summary(db_session, strike):
    newest = strike["updates"][1]
    await upsert_story_text(
        newest,
        "Unions accept a deal",
        "The metro reopens on Monday.",
        datetime.now(UTC),
        db_session,
    )

    response = await get_share_page(strike["story"])

    assert "The metro reopens on Monday. · 2 updates from 3 sources" in response.text


async def test_describes_a_story_by_its_tldr(db_session, strike):
    await update_story_overview(
        strike["story"],
        "Transit workers struck over pay. Unions have accepted a deal.",
        2,
        db_session,
    )

    response = await get_share_page(strike["story"])

    assert (
        '<meta property="og:description" content="Transit workers struck over pay. '
        'Unions have accepted a deal. · 2 updates from 3 sources">'
    ) in response.text


async def test_a_story_merged_into_another_is_not_found(db_session, strike):
    await merge_stories(strike["story"], [strike["lone"]], db_session)

    response = await get_share_page(strike["lone"])

    assert response.status_code == 404
    assert "This story isn't available" in response.text


async def test_returns_404_for_an_unknown_story(db_session):
    response = await get_share_page("00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404


async def test_is_left_out_of_the_api_schema():
    assert not any(path.startswith("/s/") for path in app.openapi()["paths"])
