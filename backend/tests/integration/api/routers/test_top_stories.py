"""Integration tests for `GET /top-stories` (routers/top_stories). Real ASGI
app and real Postgres; the candidate sets are computed from real entries and
groups as the ingest run computes them, and the ranking runs over them and
real story texts."""

from datetime import UTC, datetime

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from api.domains.ranking.crud.candidates import replace_top_story_candidates
from api.domains.ranking.service.top_stories import compute_top_story_candidates
from api.domains.stories.crud.bookmarks import insert_story_bookmark
from api.domains.stories.crud.breaking import update_breaking_verdicts
from api.domains.stories.crud.overview import update_story_overview
from api.domains.stories.crud.texts import upsert_story_text
from api.domains.stories.crud.updates import merge_stories, update_story_title
from api.domains.users.crud.feed_settings import update_user_feed_settings
from api.domains.users.crud.users import replace_user_tag_preferences
from api.main import app
from infrastructure.models.user import TagPreference
from tests.integration.api.story_helpers import StoryWorld

DAY = 24


async def get_top(
    period: str | None = None, personalized: str | None = None
) -> httpx.Response:
    params = {"period": period} if period is not None else {}
    if personalized is not None:
        params["personalized"] = personalized
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/top-stories", params=params)


@pytest.fixture
async def world(db_session, test_user):
    """Stories spread across the three windows:

    - election: 3 publishers, latest article 1 h ago
    - solo: 1 publisher, 2 h ago (day only: week and month need 2+)
    - summit: 2 publishers, 3 days ago (week and month)
    - strike: 2 publishers, 20 days ago (month only)
    - football: 2 publishers, 2 h ago, under a topic the reader muted
    """
    w = StoryWorld(db_session)
    politics = await w.tag("Top Politics")
    sport = await w.tag("Top Sport")
    await replace_user_tag_preferences(
        test_user.id, {sport: TagPreference.MUTED}, db_session
    )

    async def story(title, tag, sources, hours_old):
        entries = [
            await w.entry(tag, source=s, title=f"{title} {s}", hours_old=hours_old + i)
            for i, s in enumerate(sources)
        ]
        if len(entries) == 1:
            return entries[0]
        return await w.group(title, tag, entries)

    stories = {
        "election": await story("Election", politics, ["A", "B", "C"], 1),
        "solo": await story("Solo", politics, ["A"], 2),
        "summit": await story("Summit", politics, ["A", "B"], 3 * DAY),
        "strike": await story("Strike", politics, ["B", "C"], 20 * DAY),
        "football": await story("Football", sport, ["A", "B"], 2),
    }
    # What the ingest run does after grouping.
    await compute_top_story_candidates(datetime.now(UTC), db_session)
    return stories


async def test_returns_401_when_unauthenticated():
    response = await get_top("day")

    assert response.status_code == 401


async def test_an_unknown_period_returns_422(authenticated_user):
    response = await get_top("year")

    assert response.status_code == 422


async def test_day_ranks_the_last_24_hours(authenticated_user, world):
    response = await get_top("day")

    assert response.status_code == 200
    body = response.json()
    assert body["period"] == "day"
    window_start = datetime.fromisoformat(body["window_start"])
    window_end = datetime.fromisoformat(body["window_end"])
    assert (window_end - window_start).total_seconds() == DAY * 3600
    assert window_end <= datetime.now(UTC)
    assert [(i["candidate_id"], i["rank"]) for i in body["items"]] == [
        (world["election"], 1),
        (world["solo"], 2),
    ]


async def test_no_computed_set_returns_no_items(authenticated_user, db_session):
    await replace_top_story_candidates({}, datetime.now(UTC), db_session)

    body = (await get_top("month")).json()

    assert body["items"] == []


async def test_period_defaults_to_day(authenticated_user, world):
    response = await get_top()

    assert response.json()["period"] == "day"


async def test_week_keeps_multi_publisher_stories_from_the_past_7_days(
    authenticated_user, world
):
    body = (await get_top("week")).json()

    assert [i["candidate_id"] for i in body["items"]] == [
        world["election"],
        world["summit"],
    ]


async def test_month_reaches_back_30_days(authenticated_user, world):
    body = (await get_top("month")).json()

    assert [i["candidate_id"] for i in body["items"]] == [
        world["election"],
        world["summit"],
        world["strike"],
    ]


async def test_an_item_has_the_full_shape(authenticated_user, world):
    [election, _] = (await get_top("day")).json()["items"]

    assert election["title"] == "Election"
    assert election["publisher_count"] == 3
    assert election["publishers"] == ["A", "B", "C"]
    assert [a["title"] for a in election["articles"]] == [
        "Election A",
        "Election B",
        "Election C",
    ]
    assert election["representative_entry_id"] == election["articles"][0]["id"]
    assert [t["title"] for t in election["tags"]] == ["Top Politics"]
    assert election["regions"] == []
    assert election["matched"] == {"tags": [], "regions": [], "entities": []}
    assert election["is_paywalled"] is False
    assert election["first_seen_at"] < election["last_updated_at"]


async def test_headline_and_summary_come_only_from_existing_story_texts(
    authenticated_user, world, db_session
):
    await upsert_story_text(
        world["election"],
        "Snap election called",
        "Parliament dissolved today.",
        datetime.now(UTC),
        db_session,
        replace_headline=True,
    )

    election, solo = (await get_top("day")).json()["items"]

    assert election["headline"] == "Snap election called"
    assert election["summary"] == "Parliament dissolved today."
    assert solo["headline"] is None
    assert solo["summary"] is None


async def test_week_shows_a_storys_period_updates_and_its_earlier_ones(
    authenticated_user, db_session
):
    w = StoryWorld(db_session)
    tech = await w.tag("Top Tech")

    async def update(headline, sources, hours_old):
        entries = [
            await w.entry(tech, source=s, title=f"{headline} {s}", hours_old=hours_old)
            for s in sources
        ]
        return await w.group(headline, tech, entries)

    resigns = await update("Huang resigns", ["A", "B"], 10 * DAY)
    senators = await update("Senators react", ["A", "C"], 4 * DAY)
    returns = await update("Huang returns", ["B", "D"], 2)
    await merge_stories(resigns, [senators, returns], db_session)
    await update_story_title(resigns, "Jensen Huang scandal at Nvidia", db_session)
    await update_story_overview(
        resigns, "Huang resigned over a scandal. He has returned.", 3, db_session
    )
    lone = await update("EU AI rules", ["A", "C"], 5)
    await compute_top_story_candidates(datetime.now(UTC), db_session)

    items = {item["story_id"]: item for item in (await get_top("week")).json()["items"]}

    nvidia = items[resigns]
    assert nvidia["title"] == "Jensen Huang scandal at Nvidia"
    assert nvidia["tldr"] == "Huang resigned over a scandal. He has returned."
    assert nvidia["update_count"] == 3
    assert [u["headline"] for u in nvidia["period_updates"]] == [
        "Senators react",
        "Huang returns",
    ]
    assert [u["publisher_count"] for u in nvidia["period_updates"]] == [2, 2]
    [earlier] = nvidia["earlier_updates"]
    assert (earlier["id"], earlier["headline"]) == (resigns, "Huang resigns")
    single = items[lone]
    assert single["tldr"] is None
    assert single["update_count"] == 1
    assert [u["id"] for u in single["period_updates"]] == [lone]
    assert single["earlier_updates"] == []


@pytest.fixture
async def interests(db_session, test_user):
    """Past day stories for the Personalized switch (KER-235):

    - wide: 2 publishers, under a topic the reader has no preference for
    - niche: 1 publisher, under a topic the reader prioritised
    - muted: 3 publishers, under a topic the reader muted
    """
    w = StoryWorld(db_session)
    politics = await w.tag("Switch Politics")
    science = await w.tag("Switch Science")
    sport = await w.tag("Switch Sport")
    await replace_user_tag_preferences(
        test_user.id,
        {science: TagPreference.PRIORITY, sport: TagPreference.MUTED},
        db_session,
    )
    wide = await w.group(
        "Wide",
        politics,
        [
            await w.entry(politics, source="A", title="Wide A", hours_old=2),
            await w.entry(politics, source="B", title="Wide B", hours_old=3),
        ],
    )
    niche = await w.entry(science, source="A", title="Niche A", hours_old=4)
    await w.group(
        "Muted",
        sport,
        [
            await w.entry(sport, source=s, title=f"Muted {s}", hours_old=1)
            for s in ["A", "B", "C"]
        ],
    )
    await compute_top_story_candidates(datetime.now(UTC), db_session)
    return {"wide": wide, "niche": niche}


async def test_personalized_ranks_a_prioritised_topic_higher(
    authenticated_user, interests
):
    body = (await get_top("day")).json()

    assert [i["candidate_id"] for i in body["items"]] == [
        interests["niche"],
        interests["wide"],
    ]
    assert body["items"][0]["matched"]["tags"] != []


async def test_unpersonalized_ranks_by_coverage_and_keeps_mutes(
    authenticated_user, interests
):
    body = (await get_top("day", personalized="false")).json()

    assert [i["candidate_id"] for i in body["items"]] == [
        interests["wide"],
        interests["niche"],
    ]
    assert all(
        i["matched"] == {"tags": [], "regions": [], "entities": []}
        for i in body["items"]
    )


async def test_an_invalid_personalized_value_returns_422(authenticated_user):
    response = await get_top("day", personalized="maybe")

    assert response.status_code == 422


async def test_items_say_whether_the_reader_saved_the_story(
    authenticated_user, db_session, world
):
    await insert_story_bookmark(authenticated_user.id, world["solo"], db_session)

    items = (await get_top("day")).json()["items"]

    assert {i["story_id"]: i["bookmarked"] for i in items} == {
        world["election"]: False,
        world["solo"]: True,
    }


@pytest.fixture
async def coverage(db_session, test_user):
    """Past day stories with no preferences: `wide` has 2 publishers,
    `lone` has 1, so coverage alone ranks wide first."""
    w = StoryWorld(db_session)
    tag = await w.tag("Saved Politics")
    wide = await w.group(
        "Wide",
        tag,
        [
            await w.entry(tag, source="A", title="Wide A", hours_old=2),
            await w.entry(tag, source="B", title="Wide B", hours_old=3),
        ],
    )
    lone = await w.entry(tag, source="A", title="Lone A", hours_old=4)
    await compute_top_story_candidates(datetime.now(UTC), db_session)
    return {"wide": wide, "lone": lone}


async def test_a_saved_story_ranks_higher_when_personalized(
    authenticated_user, db_session, coverage
):
    """KER-243: saving adds SAVED_STORY_WEIGHT, enough to lift a story
    above one with a publisher more."""
    before = [i["story_id"] for i in (await get_top("day")).json()["items"]]
    assert before == [coverage["wide"], coverage["lone"]]

    await insert_story_bookmark(authenticated_user.id, coverage["lone"], db_session)

    personal = [i["story_id"] for i in (await get_top("day")).json()["items"]]
    unpersonal = [
        i["story_id"]
        for i in (await get_top("day", personalized="false")).json()["items"]
    ]
    assert personal == [coverage["lone"], coverage["wide"]]
    assert unpersonal == [coverage["wide"], coverage["lone"]]


async def test_a_breaking_story_ranks_higher_and_is_flagged(
    authenticated_user, db_session, coverage
):
    """KER-264: breaking adds BREAKING_WEIGHT when personalized, and the
    item says it's breaking either way."""
    # A standalone story's update is keyed by its entry's id.
    await update_breaking_verdicts(
        {coverage["lone"]: True}, datetime.now(UTC), db_session
    )

    personal = (await get_top("day")).json()["items"]
    unpersonal = (await get_top("day", personalized="false")).json()["items"]

    assert [(i["story_id"], i["is_breaking"]) for i in personal] == [
        (coverage["lone"], True),
        (coverage["wide"], False),
    ]
    assert [(i["story_id"], i["is_breaking"]) for i in unpersonal] == [
        (coverage["wide"], False),
        (coverage["lone"], True),
    ]


async def test_a_reader_who_opted_out_sees_no_breaking_boost_or_flag(
    authenticated_user, db_session, coverage
):
    await update_breaking_verdicts(
        {coverage["lone"]: True}, datetime.now(UTC), db_session
    )
    await update_user_feed_settings(
        authenticated_user.id, db_session, include_breaking_news=False
    )

    items = (await get_top("day")).json()["items"]

    assert [(i["story_id"], i["is_breaking"]) for i in items] == [
        (coverage["wide"], False),
        (coverage["lone"], False),
    ]
