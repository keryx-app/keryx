"""Integration tests for the `/users/me/tags` and `/users/me/regions`
endpoints (routers/users_me).

Real ASGI app + real Postgres (see tests/integration/api/conftest.py for the
`authenticated_user` fixture). Every tag/region resolves to `normal` until
the user stores a non-`normal` preference for it.
"""

from datetime import UTC, datetime

import httpx
from httpx import ASGITransport, AsyncClient

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.ranking.crud.user_feed import select_user_feed_cache_page
from api.domains.stories.crud.updates import insert_missing_story_updates
from api.domains.taxonomy.crud.regions import insert_region
from api.domains.taxonomy.crud.tags import select_tag_category_by_name
from api.domains.taxonomy.service.tags import register_tag, register_tag_category
from api.main import app
from infrastructure.models.news import FeedType, RegionKind

TAGS_URL = "/users/me/tags"
ONBOARDING_URL = "/users/me/onboarding"
REGIONS_URL = "/users/me/regions"
SEEN_URL = "/users/me/seen"


async def get_tags() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(TAGS_URL)


async def put_tags(payload: dict) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.put(TAGS_URL, json=payload)


async def get_regions() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(REGIONS_URL)


async def put_regions(payload: dict) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.put(REGIONS_URL, json=payload)


async def post_onboarding() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(ONBOARDING_URL)


async def create_tag(db_session, title="Football", category_name="Sports"):
    category = await select_tag_category_by_name(category_name, db_session)
    if category is None:
        category = await register_tag_category(category_name, db_session)
    return await register_tag(title, category.id, db_session)


async def test_get_tags_returns_401_when_unauthenticated():
    assert (await get_tags()).status_code == 401


async def test_put_tags_returns_401_when_unauthenticated():
    assert (await put_tags({"preferences": []})).status_code == 401


async def test_get_tags_lists_every_tag_as_normal_by_default(
    authenticated_user, db_session
):
    football = await create_tag(db_session)
    ai = await create_tag(db_session, title="AI", category_name="Technology")

    response = await get_tags()

    assert response.status_code == 200
    by_id = {t["id"]: t for t in response.json()["tags"]}
    assert by_id[football.id]["preference"] == "normal"
    assert by_id[ai.id]["preference"] == "normal"
    assert by_id[football.id]["category"]["name"] == "Sports"


async def test_put_tags_persists_non_normal_preferences(authenticated_user, db_session):
    football = await create_tag(db_session)
    cricket = await create_tag(db_session, title="Cricket", category_name="Sports")

    response = await put_tags(
        {
            "preferences": [
                {"tag_id": football.id, "preference": "muted"},
                {"tag_id": cricket.id, "preference": "priority"},
            ]
        }
    )

    assert response.status_code == 200
    by_id = {t["id"]: t["preference"] for t in response.json()["tags"]}
    assert by_id == {football.id: "muted", cricket.id: "priority"}

    follow_up = {t["id"]: t["preference"] for t in (await get_tags()).json()["tags"]}
    assert follow_up == {football.id: "muted", cricket.id: "priority"}


async def test_put_tags_is_a_full_replace_and_normal_resets_to_default(
    authenticated_user, db_session
):
    football = await create_tag(db_session)
    await put_tags({"preferences": [{"tag_id": football.id, "preference": "muted"}]})

    response = await put_tags(
        {"preferences": [{"tag_id": football.id, "preference": "normal"}]}
    )

    assert response.status_code == 200
    assert response.json()["tags"][0]["preference"] == "normal"


async def test_put_tags_with_unknown_id_returns_400_and_leaves_state(
    authenticated_user, db_session
):
    football = await create_tag(db_session)
    await put_tags({"preferences": [{"tag_id": football.id, "preference": "muted"}]})

    response = await put_tags(
        {"preferences": [{"tag_id": "does-not-exist", "preference": "muted"}]}
    )

    assert response.status_code == 400
    assert "does-not-exist" in response.json()["detail"]
    assert (await get_tags()).json()["tags"][0]["preference"] == "muted"


async def test_put_tags_with_duplicate_id_returns_400(authenticated_user, db_session):
    football = await create_tag(db_session)

    response = await put_tags(
        {
            "preferences": [
                {"tag_id": football.id, "preference": "muted"},
                {"tag_id": football.id, "preference": "priority"},
            ]
        }
    )

    assert response.status_code == 400


async def test_put_tags_with_invalid_preference_returns_422(
    authenticated_user, db_session
):
    football = await create_tag(db_session)

    response = await put_tags(
        {"preferences": [{"tag_id": football.id, "preference": "loud"}]}
    )

    assert response.status_code == 422


async def test_complete_onboarding_returns_401_when_unauthenticated():
    assert (await post_onboarding()).status_code == 401


async def test_complete_onboarding_sets_the_flag(authenticated_user, db_session):
    assert authenticated_user.has_completed_onboarding is False

    response = await post_onboarding()

    assert response.status_code == 204
    await db_session.refresh(authenticated_user)
    assert authenticated_user.has_completed_onboarding is True


async def test_complete_onboarding_is_idempotent(authenticated_user, db_session):
    assert (await post_onboarding()).status_code == 204
    assert (await post_onboarding()).status_code == 204

    await db_session.refresh(authenticated_user)
    assert authenticated_user.has_completed_onboarding is True


async def create_tagged_news_entry(db_session, tag_id: str) -> str:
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
    [entry_id] = await select_news_entry_ids_by_external_ids(["ext-1"], db_session)
    await set_news_entry_tag(entry_id, tag_id, db_session)
    await insert_missing_story_updates(db_session)
    return entry_id


async def test_put_tags_immediately_refreshes_the_feed_cache(
    authenticated_user, db_session
):
    football = await create_tag(db_session)
    entry_id = await create_tagged_news_entry(db_session, football.id)

    response = await put_tags(
        {"preferences": [{"tag_id": football.id, "preference": "priority"}]}
    )

    assert response.status_code == 200
    cached = await select_user_feed_cache_page(authenticated_user.id, 20, 0, db_session)
    assert cached == [entry_id]


async def test_complete_onboarding_immediately_populates_the_feed_cache(
    authenticated_user, db_session
):
    football = await create_tag(db_session)
    entry_id = await create_tagged_news_entry(db_session, football.id)

    response = await post_onboarding()

    assert response.status_code == 204
    cached = await select_user_feed_cache_page(authenticated_user.id, 20, 0, db_session)
    assert cached == [entry_id]


async def test_get_regions_returns_401_when_unauthenticated():
    assert (await get_regions()).status_code == 401


async def test_put_regions_returns_401_when_unauthenticated():
    assert (await put_regions({"preferences": []})).status_code == 401


async def test_get_regions_lists_every_region_as_normal_by_default(
    authenticated_user, db_session
):
    """Areas are listed too, so the UI can group countries under them."""
    europe = await insert_region("Europe", RegionKind.AREA, None, db_session)
    france = await insert_region("France", RegionKind.COUNTRY, europe.id, db_session)
    eu = await insert_region("EU", RegionKind.ALLIANCE, None, db_session)

    response = await get_regions()

    assert response.status_code == 200
    by_id = {r["id"]: r for r in response.json()["regions"]}
    assert {
        region_id: (r["kind"], r["parent_id"], r["preference"])
        for region_id, r in by_id.items()
    } == {
        europe.id: ("area", None, "normal"),
        france.id: ("country", europe.id, "normal"),
        eu.id: ("alliance", None, "normal"),
    }


async def test_put_regions_persists_non_normal_preferences(
    authenticated_user, db_session
):
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)
    eu = await insert_region("EU", RegionKind.ALLIANCE, None, db_session)

    response = await put_regions(
        {
            "preferences": [
                {"region_id": france.id, "preference": "fewer"},
                {"region_id": eu.id, "preference": "priority"},
            ]
        }
    )

    assert response.status_code == 200
    by_id = {r["id"]: r["preference"] for r in response.json()["regions"]}
    assert by_id == {france.id: "fewer", eu.id: "priority"}

    follow_up = {
        r["id"]: r["preference"] for r in (await get_regions()).json()["regions"]
    }
    assert follow_up == {france.id: "fewer", eu.id: "priority"}


async def test_put_regions_is_a_full_replace_and_normal_resets_to_default(
    authenticated_user, db_session
):
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)
    await put_regions(
        {"preferences": [{"region_id": france.id, "preference": "fewer"}]}
    )

    response = await put_regions(
        {"preferences": [{"region_id": france.id, "preference": "normal"}]}
    )

    assert response.status_code == 200
    assert response.json()["regions"][0]["preference"] == "normal"


async def test_put_regions_with_unknown_id_returns_400_and_leaves_state(
    authenticated_user, db_session
):
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)
    await put_regions(
        {"preferences": [{"region_id": france.id, "preference": "fewer"}]}
    )

    response = await put_regions(
        {"preferences": [{"region_id": "does-not-exist", "preference": "fewer"}]}
    )

    assert response.status_code == 400
    assert "does-not-exist" in response.json()["detail"]
    assert (await get_regions()).json()["regions"][0]["preference"] == "fewer"


async def test_put_regions_with_area_id_returns_400(authenticated_user, db_session):
    """Areas only group countries; they can't carry a preference."""
    europe = await insert_region("Europe", RegionKind.AREA, None, db_session)

    response = await put_regions(
        {"preferences": [{"region_id": europe.id, "preference": "priority"}]}
    )

    assert response.status_code == 400
    assert europe.id in response.json()["detail"]


async def test_put_regions_with_duplicate_id_returns_400(
    authenticated_user, db_session
):
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)

    response = await put_regions(
        {
            "preferences": [
                {"region_id": france.id, "preference": "fewer"},
                {"region_id": france.id, "preference": "priority"},
            ]
        }
    )

    assert response.status_code == 400


async def test_put_regions_with_invalid_preference_returns_422(
    authenticated_user, db_session
):
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)

    response = await put_regions(
        {"preferences": [{"region_id": france.id, "preference": "muted"}]}
    )

    assert response.status_code == 422


async def test_put_regions_immediately_refreshes_the_feed_cache(
    authenticated_user, db_session
):
    football = await create_tag(db_session)
    entry_id = await create_tagged_news_entry(db_session, football.id)
    france = await insert_region("France", RegionKind.COUNTRY, None, db_session)

    response = await put_regions(
        {"preferences": [{"region_id": france.id, "preference": "priority"}]}
    )

    assert response.status_code == 200
    cached = await select_user_feed_cache_page(authenticated_user.id, 20, 0, db_session)
    assert cached == [entry_id]


async def post_seen() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(SEEN_URL)


async def test_post_seen_requires_authentication():
    assert (await post_seen()).status_code == 401


async def test_post_seen_returns_null_first_then_the_time_of_the_first_call(
    authenticated_user,
):
    before = datetime.now(UTC)
    first = await post_seen()
    after = datetime.now(UTC)

    assert first.status_code == 200
    assert first.json() == {"previous_seen_at": None}

    second = await post_seen()

    assert second.status_code == 200
    previous = datetime.fromisoformat(second.json()["previous_seen_at"])
    assert before <= previous <= after
