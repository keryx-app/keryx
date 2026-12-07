"""Integration tests for `GET /stories/{story_id}` (routers/stories): a story's
landing page. Real ASGI app and Postgres; the Inngest send is mocked."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from api.domains.engagement.crud.bookmarks import insert_bookmark
from api.domains.stories.crud.bookmarks import insert_story_bookmark
from api.domains.stories.crud.breaking import update_breaking_verdicts
from api.domains.stories.crud.overview import update_story_overview
from api.domains.stories.crud.texts import upsert_story_text
from api.domains.stories.crud.updates import merge_stories, update_story_title
from api.domains.users.crud.feed_settings import update_user_feed_settings
from api.main import app
from tests.integration.api.story_helpers import StoryWorld


async def get_story(story_id: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(f"/stories/{story_id}")


@pytest.fixture
def inngest_send():
    send = AsyncMock()
    with patch("api.domains.stories.service.pages.get_inngest_client") as client:
        client.return_value.send = send
        yield send


@pytest.fixture
async def strike(db_session):
    """A three-update story, oldest update first, plus a lone story."""
    world = StoryWorld(db_session)
    tag = await world.tag("Story Page Politics")
    announce = await world.entry(
        tag, source="Reuters", title="Strike called", hours_old=150
    )
    shutdown_a = await world.entry(tag, source="AP", title="Metro shut", hours_old=100)
    shutdown_b = await world.entry(
        tag, source="BBC", title="Metro closed", hours_old=99
    )
    deal = await world.entry(tag, source="Reuters", title="Deal reached", hours_old=3)
    first = await world.group("Unions call a strike", tag, [announce])
    second = await world.group("Strike shuts the metro", tag, [shutdown_a, shutdown_b])
    third = await world.group("Unions accept a deal", tag, [deal])
    await merge_stories(first, [second, third], db_session)
    await update_story_title(first, "Lisbon transit strike", db_session)
    lone = await world.entry(tag, source="AP", title="Low-emission zone approved")
    return {
        "story": first,
        "updates": [first, second, third],
        "articles": {"shutdown_b": shutdown_b, "deal": deal},
        "lone": lone,
    }


async def test_returns_401_when_unauthenticated(db_session, strike):
    response = await get_story(strike["story"])

    assert response.status_code == 401


async def test_returns_the_story_with_its_updates_oldest_first(
    authenticated_user, db_session, strike, inngest_send
):
    await insert_bookmark(
        authenticated_user.id, strike["articles"]["shutdown_b"], db_session
    )

    response = await get_story(strike["story"])

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == strike["story"]
    assert body["title"] == "Lisbon transit strike"
    assert body["tldr"] is None
    assert body["update_count"] == 3
    assert body["publisher_count"] == 3
    assert [t["name"] for t in body["tags"]] == ["Story Page Politics"]
    assert body["regions"] == []
    assert body["latest_entry_at"] is not None
    assert [u["id"] for u in body["updates"]] == strike["updates"]
    assert [u["headline"] for u in body["updates"]] == [
        "Unions call a strike",
        "Strike shuts the metro",
        "Unions accept a deal",
    ]
    shutdown = body["updates"][1]
    assert [a["title"] for a in shutdown["articles"]] == ["Metro closed", "Metro shut"]
    assert [a["bookmarked"] for a in shutdown["articles"]] == [True, False]
    assert shutdown["articles"][0]["publisher"] == "BBC"


async def test_asks_for_missing_summaries_once_per_request(
    authenticated_user, db_session, strike, inngest_send
):

    await upsert_story_text(
        strike["updates"][2],
        "Unions accept a deal",
        "Services restart.",
        datetime.now(UTC),
        db_session,
    )

    body = (await get_story(strike["story"])).json()

    pending = {u["id"]: (u["summary"], u["summary_pending"]) for u in body["updates"]}
    assert pending == {
        strike["updates"][0]: (None, True),
        strike["updates"][1]: (None, True),
        strike["updates"][2]: ("Services restart.", False),
    }
    [event] = inngest_send.await_args.args
    assert event.name == "stories/texts.requested"
    assert event.data["item_ids"] == sorted(strike["updates"][:2])


async def test_a_page_still_loads_when_the_summary_request_fails(
    authenticated_user, strike, inngest_send
):
    inngest_send.side_effect = RuntimeError("inngest down")

    response = await get_story(strike["story"])

    assert response.status_code == 200


async def test_a_lone_story_is_titled_by_its_article(
    authenticated_user, strike, inngest_send
):
    body = (await get_story(strike["lone"])).json()

    assert body["title"] == "Low-emission zone approved"
    assert body["update_count"] == 1
    [update] = body["updates"]
    assert update["headline"] == "Low-emission zone approved"


async def test_a_story_merged_into_another_is_not_found(
    authenticated_user, db_session, strike, inngest_send
):
    await merge_stories(strike["story"], [strike["lone"]], db_session)

    response = await get_story(strike["lone"])

    assert response.status_code == 404


async def test_returns_404_for_an_unknown_story(authenticated_user, inngest_send):
    response = await get_story("00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404


async def test_says_whether_the_reader_saved_the_story(
    authenticated_user, db_session, strike, inngest_send
):
    assert (await get_story(strike["story"])).json()["bookmarked"] is False

    await insert_story_bookmark(authenticated_user.id, strike["story"], db_session)

    assert (await get_story(strike["story"])).json()["bookmarked"] is True


async def test_updates_say_whether_they_are_breaking_news(
    authenticated_user, db_session, strike, inngest_send
):
    """The deal (3 h old) is breaking; the shutdown was judged breaking too
    but its first article is 100 h old, so it no longer counts."""
    first, second, third = strike["updates"]
    await update_breaking_verdicts(
        {second: True, third: True}, datetime.now(UTC), db_session
    )

    body = (await get_story(strike["story"])).json()

    assert [u["is_breaking"] for u in body["updates"]] == [False, False, True]


async def test_no_update_is_breaking_for_a_reader_who_opted_out(
    authenticated_user, db_session, strike, inngest_send
):
    third = strike["updates"][2]
    await update_breaking_verdicts({third: True}, datetime.now(UTC), db_session)
    await update_user_feed_settings(
        authenticated_user.id, db_session, include_breaking_news=False
    )

    body = (await get_story(strike["story"])).json()

    assert [u["is_breaking"] for u in body["updates"]] == [False, False, False]


async def test_returns_the_story_tldr(
    authenticated_user, db_session, strike, inngest_send
):
    await update_story_overview(
        strike["story"], "Transit workers struck. A deal ended it.", 3, db_session
    )

    response = await get_story(strike["story"])

    assert response.status_code == 200
    assert response.json()["tldr"] == "Transit workers struck. A deal ended it."
