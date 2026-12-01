"""Integration tests for the `GET /news` endpoint (routers/news).

These use a real ASGI app instance and a real Postgres instance (see
tests/integration/conftest.py and tests/integration/api/conftest.py for the
`authenticated_user` fixture) -- no mocking -- since the behavior under test
is the request/response wiring, the authentication requirement, and the
muted-tag filtering/ordering/pagination behavior that spans the router,
service, and crud layers down to the real `news_entries` and `selected_tags`
tables.

Since the tag-preference change, every tag resolves to `normal` unless the
user has explicitly stored a `muted` / `priority` for it, so the feed shows
*every* tagged entry by default and only hides entries whose tags the user
has muted.
"""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select

from api.domains.engagement.crud.bookmarks import insert_bookmark
from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.entry_entities import link_entities_to_news_entry
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.ranking.service.feed import refresh_feed_cache_for_user
from api.domains.stories.crud.breaking import update_breaking_verdicts
from api.domains.stories.crud.updates import (
    insert_missing_story_updates,
    insert_story_update,
    merge_stories,
    update_story_title,
    upsert_standalone_story_update,
)
from api.domains.taxonomy.crud.entities import get_or_create_entities
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from api.domains.users.crud.entity_preferences import upsert_entity_preference
from api.domains.users.crud.feed_settings import update_user_feed_settings
from api.domains.users.crud.users import replace_user_tag_preferences
from api.main import app
from api.platform.database import SessionLocal, engine
from infrastructure.models.news import FeedType, NewsEntryModel
from infrastructure.models.user import EntityRule, TagPreference, User

NEWS_URL = "/news"
FEED_TAGS_URL = "/news/tags"


async def get_news(
    params: dict | None = None, *, user: User | None = None
) -> httpx.Response:
    """`GET /news` now reads a precomputed cache instead of scoring live,
    so any test that expects the endpoint to reflect data it just set up
    (via crud calls that bypass the trigger points in
    api.routers.users_me) must pass `user=` to refresh that user's
    cache first, using a separate connection -- exactly like the real
    background refresh would, and safe because every crud write this test
    suite uses already commits internally (see insert_news_entries et al.)."""
    if user is not None:
        async with SessionLocal() as db:
            await insert_missing_story_updates(db)
            await refresh_feed_cache_for_user(user.id, db)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(NEWS_URL, params=params)


async def get_feed_tags(*, user: User | None = None) -> httpx.Response:
    """Mirrors `get_news`'s cache-refresh-then-request shape -- `GET
    /news/tags` reads the same `user_feed_items` cache `GET /news` does."""
    if user is not None:
        async with SessionLocal() as db:
            await insert_missing_story_updates(db)
            await refresh_feed_cache_for_user(user.id, db)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(FEED_TAGS_URL)


@pytest.fixture
async def reuters_source(db_session):
    """A persisted `NewsFeed` a test can create news entries under."""
    news_source = await insert_news_source("Reuters Test Source", False, db_session)
    return await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )


@pytest.fixture
async def ap_source(db_session):
    """A second persisted `NewsFeed`, distinct from `reuters_source`, so a
    test can assert that a tagged entry is included regardless of which
    source it belongs to -- the endpoint no longer filters by source."""
    news_source = await insert_news_source("AP Test Source", False, db_session)
    return await insert_news_feed(
        "AP", "https://example.com/ap.xml", FeedType.RSS, news_source.id, db_session
    )


@pytest.fixture
async def paywalled_source(db_session):
    """A persisted `NewsFeed` belonging to a paywalled `NewsSource`."""
    news_source = await insert_news_source("Paywalled Test Source", True, db_session)
    return await insert_news_feed(
        "Paywalled Feed",
        "https://example.com/paywalled.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )


@pytest.fixture
async def football_tag(db_session):
    """A persisted `Tag` (under a "Sports" category)."""
    category = await insert_tag_category("Sports", db_session)
    return await insert_tag("Football", category.id, db_session)


@pytest.fixture
async def ai_tag(db_session):
    """A second persisted `Tag` (under a "Technology" category), distinct from
    `football_tag`, so tests can assert that muting one tag leaves entries
    tagged with the other visible."""
    category = await insert_tag_category("Technology", db_session)
    return await insert_tag("AI", category.id, db_session)


@pytest.fixture
def create_news_entry(db_session):
    """Factory fixture for persisting a news entry under a given source, since
    each test needs a different combination of source/external_id/pub_date."""

    async def _create_news_entry(
        feed_id: str,
        external_id: str,
        title: str = "A News Title",
        pub_date: str = "2024-01-01T10:00:00Z",
    ):
        item = NewsItem(
            title=title,
            link=f"https://example.com/articles/{external_id}",
            pub_date=pub_date,
            external_id=external_id,
        )
        [created] = await insert_news_entries([item], feed_id, db_session)
        return created

    return _create_news_entry


@pytest.fixture
def tag_news_entry(db_session):
    """Factory fixture for assigning a tag to a persisted news entry, looked
    up by the `external_id` it was created with."""

    async def _tag_news_entry(external_id: str, tag_id: str) -> None:
        [entry_id] = await select_news_entry_ids_by_external_ids(
            [external_id], db_session
        )
        await set_news_entry_tag(entry_id, tag_id, db_session)

    return _tag_news_entry


@pytest.fixture
def mute_tags(db_session, authenticated_user):
    """Factory: set `authenticated_user`'s preference to `muted` for a set of
    tag ids (everything else stays `normal`)."""

    async def _mute_tags(tag_ids: list[str]) -> None:
        await replace_user_tag_preferences(
            authenticated_user.id,
            dict.fromkeys(tag_ids, TagPreference.MUTED),
            db_session,
        )

    return _mute_tags


@pytest.fixture
def set_priority(db_session, authenticated_user):
    """Factory: set `authenticated_user`'s preference to `priority` for a set
    of tag ids."""

    async def _set_priority(tag_ids: list[str]) -> None:
        await replace_user_tag_preferences(
            authenticated_user.id,
            dict.fromkeys(tag_ids, TagPreference.PRIORITY),
            db_session,
        )

    return _set_priority


async def test_get_news_returns_401_when_unauthenticated():
    response = await get_news()

    assert response.status_code == 401


async def test_get_news_shows_every_tagged_entry_when_nothing_is_muted(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
    ai_tag,
):
    await create_news_entry(reuters_source.id, "ext-football")
    await create_news_entry(reuters_source.id, "ext-ai")
    await tag_news_entry("ext-football", football_tag.id)
    await tag_news_entry("ext-ai", ai_tag.id)

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert {item["external_id"] for item in body["items"]} == {
        "ext-football",
        "ext-ai",
    }
    assert body["pagination"] == {"total": 2, "limit": 20, "offset": 0}


async def test_get_news_excludes_entries_whose_tag_is_muted(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    mute_tags,
    football_tag,
    ai_tag,
):
    await create_news_entry(reuters_source.id, "ext-football")
    await create_news_entry(reuters_source.id, "ext-ai")
    await tag_news_entry("ext-football", football_tag.id)
    await tag_news_entry("ext-ai", ai_tag.id)
    await mute_tags([football_tag.id])

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == ["ext-ai"]
    assert body["pagination"]["total"] == 1


async def test_get_news_excludes_untagged_entries(
    authenticated_user,
    reuters_source,
    create_news_entry,
):
    await create_news_entry(reuters_source.id, "ext-untagged")

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["pagination"]["total"] == 0


async def test_get_news_returns_empty_page_when_every_matching_tag_is_muted(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    mute_tags,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-football")
    await tag_news_entry("ext-football", football_tag.id)
    await mute_tags([football_tag.id])

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["pagination"]["total"] == 0


async def test_get_news_orders_priority_tagged_entries_before_normal(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    set_priority,
    football_tag,
    ai_tag,
):
    """A `priority` tag now outranks `normal` in the personalized score.
    Both entries share the same (default) `pub_date`, so recency ties and
    `tag_weight` alone decides the order."""
    await create_news_entry(reuters_source.id, "ext-football")
    await create_news_entry(reuters_source.id, "ext-ai")
    await tag_news_entry("ext-football", football_tag.id)
    await tag_news_entry("ext-ai", ai_tag.id)
    await set_priority([football_tag.id])

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == [
        "ext-football",
        "ext-ai",
    ]


async def test_get_news_orders_by_personalized_score_over_pure_recency(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    set_priority,
    football_tag,
    ai_tag,
):
    """A less-recent article whose tag the user has prioritised outranks a
    fresher article they have no signal on -- proves the feed sorts by the
    personalized score end-to-end, not by `date` alone."""
    now = datetime.now(UTC)
    await create_news_entry(
        reuters_source.id,
        "ext-older-liked",
        pub_date=(now - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    await create_news_entry(
        reuters_source.id,
        "ext-newer-bland",
        pub_date=(now - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    await tag_news_entry("ext-older-liked", football_tag.id)
    await tag_news_entry("ext-newer-bland", ai_tag.id)
    await set_priority([football_tag.id])

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == [
        "ext-older-liked",
        "ext-newer-bland",
    ]


async def test_get_news_includes_nested_news_feed_without_feed_url_or_feed_type(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-reuters")
    await tag_news_entry("ext-reuters", football_tag.id)

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    [item] = response.json()["items"]
    assert item["news_feed"] == {
        "id": reuters_source.id,
        "name": "Reuters",
    }


async def test_get_news_includes_tag_and_category_when_entry_is_tagged(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-reuters")
    await tag_news_entry("ext-reuters", football_tag.id)

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    [item] = response.json()["items"]
    assert item["tag"] == {
        "id": football_tag.id,
        "title": "Football",
        "category": {"id": football_tag.category_id, "name": "Sports"},
    }


async def test_get_news_includes_entries_regardless_of_news_feed(
    authenticated_user,
    reuters_source,
    ap_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    """Which news feed an entry came from does not matter -- only whether
    the user has muted its tag."""
    await create_news_entry(ap_source.id, "ext-ap")
    await tag_news_entry("ext-ap", football_tag.id)

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == ["ext-ap"]


async def test_get_news_orders_items_by_date_descending(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    await create_news_entry(
        reuters_source.id, "ext-oldest", pub_date="2024-01-01T10:00:00Z"
    )
    await create_news_entry(
        reuters_source.id, "ext-newest", pub_date="2024-01-03T10:00:00Z"
    )
    await create_news_entry(
        reuters_source.id, "ext-middle", pub_date="2024-01-02T10:00:00Z"
    )
    for external_id in ("ext-oldest", "ext-newest", "ext-middle"):
        await tag_news_entry(external_id, football_tag.id)

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == [
        "ext-newest",
        "ext-middle",
        "ext-oldest",
    ]


async def test_get_news_pages_through_results_with_limit_and_offset(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    await create_news_entry(
        reuters_source.id, "ext-oldest", pub_date="2024-01-01T10:00:00Z"
    )
    await create_news_entry(
        reuters_source.id, "ext-newest", pub_date="2024-01-03T10:00:00Z"
    )
    await create_news_entry(
        reuters_source.id, "ext-middle", pub_date="2024-01-02T10:00:00Z"
    )
    for external_id in ("ext-oldest", "ext-newest", "ext-middle"):
        await tag_news_entry(external_id, football_tag.id)

    response = await get_news(params={"limit": 1, "offset": 1}, user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == ["ext-middle"]
    assert body["pagination"] == {"total": 3, "limit": 1, "offset": 1}


async def test_get_news_total_reflects_full_count_not_page_size(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    for i in range(5):
        await create_news_entry(
            reuters_source.id, f"ext-{i}", pub_date=f"2024-01-0{i + 1}T10:00:00Z"
        )
        await tag_news_entry(f"ext-{i}", football_tag.id)

    response = await get_news(params={"limit": 2, "offset": 0}, user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 2
    assert body["pagination"]["total"] == 5


async def test_get_news_with_invalid_limit_returns_422(authenticated_user):
    response = await get_news(params={"limit": 0}, user=authenticated_user)

    assert response.status_code == 422


async def test_get_news_with_invalid_offset_returns_422(authenticated_user):
    response = await get_news(params={"offset": -1}, user=authenticated_user)

    assert response.status_code == 422


@pytest.fixture
def bookmark_entry(db_session, authenticated_user):
    """Factory: bookmark the entry for `authenticated_user`, looked up by
    the `external_id` it was created with."""

    async def _bookmark_entry(external_id: str) -> None:
        [entry_id] = await select_news_entry_ids_by_external_ids(
            [external_id], db_session
        )
        await insert_bookmark(authenticated_user.id, entry_id, db_session)

    return _bookmark_entry


async def test_get_news_items_carry_no_vote_field(
    authenticated_user, reuters_source, create_news_entry, tag_news_entry, football_tag
):
    await create_news_entry(reuters_source.id, "ext-1")
    await tag_news_entry("ext-1", football_tag.id)

    response = await get_news(user=authenticated_user)

    [item] = response.json()["items"]
    assert "vote" not in item


def test_the_api_exposes_no_vote_endpoints():
    paths = app.openapi()["paths"]

    assert [path for path in paths if path.endswith("/vote")] == []


@pytest.fixture
def group_news_entries(db_session):
    """Factory: create a shared story update directly (bypassing the embedding
    pipeline, which is tested separately) linking the given entries,
    looked up by the external_ids they were created with."""

    async def _group_news_entries(
        title: str, tag_id: str, external_ids: list[str]
    ) -> str:
        entry_ids = await select_news_entry_ids_by_external_ids(
            external_ids, db_session
        )
        return await insert_story_update(title, tag_id, entry_ids, db_session)

    return _group_news_entries


async def test_get_news_returns_a_group_item_with_its_members_nested(
    authenticated_user,
    reuters_source,
    ap_source,
    create_news_entry,
    tag_news_entry,
    group_news_entries,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-1", title="Team wins big")
    await create_news_entry(ap_source.id, "ext-2", title="Local club triumphs")
    await tag_news_entry("ext-1", football_tag.id)
    await tag_news_entry("ext-2", football_tag.id)
    await group_news_entries(
        "Team secures championship win", football_tag.id, ["ext-1", "ext-2"]
    )

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert body["pagination"]["total"] == 1
    [item] = body["items"]
    assert item["type"] == "group"
    assert item["title"] == "Team secures championship win"
    assert item["tag"] == {
        "id": football_tag.id,
        "title": "Football",
        "category": {"id": football_tag.category_id, "name": "Sports"},
    }
    assert {entry["external_id"] for entry in item["entries"]} == {"ext-1", "ext-2"}


async def test_get_news_returns_standalone_entries_with_type_entry(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-solo")
    await tag_news_entry("ext-solo", football_tag.id)

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    [item] = response.json()["items"]
    assert item["type"] == "entry"
    assert item["external_id"] == "ext-solo"
    assert item["story"] is None


async def test_get_news_shows_groups_and_standalone_entries_together(
    authenticated_user,
    reuters_source,
    ap_source,
    create_news_entry,
    tag_news_entry,
    group_news_entries,
    football_tag,
    ai_tag,
):
    await create_news_entry(reuters_source.id, "ext-grouped-1")
    await create_news_entry(ap_source.id, "ext-grouped-2")
    await create_news_entry(reuters_source.id, "ext-standalone")
    await tag_news_entry("ext-grouped-1", football_tag.id)
    await tag_news_entry("ext-grouped-2", football_tag.id)
    await tag_news_entry("ext-standalone", ai_tag.id)
    await group_news_entries(
        "Shared story", football_tag.id, ["ext-grouped-1", "ext-grouped-2"]
    )

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert body["pagination"]["total"] == 2
    types_by_item = {
        item.get("external_id", item.get("id")): item["type"] for item in body["items"]
    }
    assert set(types_by_item.values()) == {"group", "entry"}


async def test_get_news_returns_false_bookmarked_when_not_bookmarked(
    authenticated_user, reuters_source, create_news_entry, tag_news_entry, football_tag
):
    await create_news_entry(reuters_source.id, "ext-1")
    await tag_news_entry("ext-1", football_tag.id)

    response = await get_news(user=authenticated_user)

    [item] = response.json()["items"]
    assert item["bookmarked"] is False


async def test_get_news_returns_true_bookmarked_for_a_bookmarked_entry(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    bookmark_entry,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-1")
    await tag_news_entry("ext-1", football_tag.id)
    await bookmark_entry("ext-1")

    response = await get_news(user=authenticated_user)

    [item] = response.json()["items"]
    assert item["bookmarked"] is True


async def test_get_news_reflects_bookmarked_status_for_entries_within_a_group(
    authenticated_user,
    reuters_source,
    ap_source,
    create_news_entry,
    tag_news_entry,
    group_news_entries,
    bookmark_entry,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-1")
    await create_news_entry(ap_source.id, "ext-2")
    await tag_news_entry("ext-1", football_tag.id)
    await tag_news_entry("ext-2", football_tag.id)
    await bookmark_entry("ext-1")
    await group_news_entries("Shared story", football_tag.id, ["ext-1", "ext-2"])

    response = await get_news(user=authenticated_user)

    [item] = response.json()["items"]
    bookmarked_by_external_id = {
        entry["external_id"]: entry["bookmarked"] for entry in item["entries"]
    }
    assert bookmarked_by_external_id == {"ext-1": True, "ext-2": False}


async def test_get_feed_tags_returns_401_when_unauthenticated():
    response = await get_feed_tags()

    assert response.status_code == 401


async def test_get_feed_tags_returns_tags_present_in_feed(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-football")
    await tag_news_entry("ext-football", football_tag.id)

    response = await get_feed_tags(user=authenticated_user)

    assert response.status_code == 200
    assert response.json() == {
        "tags": [
            {
                "id": football_tag.id,
                "title": "Football",
                "category": {"id": football_tag.category_id, "name": "Sports"},
            }
        ]
    }


async def test_get_feed_tags_excludes_untagged_entries(
    authenticated_user, reuters_source, create_news_entry
):
    await create_news_entry(reuters_source.id, "ext-untagged")

    response = await get_feed_tags(user=authenticated_user)

    assert response.status_code == 200
    assert response.json() == {"tags": []}


async def test_get_feed_tags_excludes_tags_the_user_has_muted(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    mute_tags,
    football_tag,
    ai_tag,
):
    await create_news_entry(reuters_source.id, "ext-football")
    await create_news_entry(reuters_source.id, "ext-ai")
    await tag_news_entry("ext-football", football_tag.id)
    await tag_news_entry("ext-ai", ai_tag.id)
    await mute_tags([football_tag.id])

    response = await get_feed_tags(user=authenticated_user)

    assert response.status_code == 200
    assert response.json() == {
        "tags": [
            {
                "id": ai_tag.id,
                "title": "AI",
                "category": {"id": ai_tag.category_id, "name": "Technology"},
            }
        ]
    }


async def test_get_feed_tags_orders_by_frequency_descending(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
    ai_tag,
):
    await create_news_entry(reuters_source.id, "ext-football")
    await create_news_entry(reuters_source.id, "ext-ai-1")
    await create_news_entry(reuters_source.id, "ext-ai-2")
    await tag_news_entry("ext-football", football_tag.id)
    await tag_news_entry("ext-ai-1", ai_tag.id)
    await tag_news_entry("ext-ai-2", ai_tag.id)

    response = await get_feed_tags(user=authenticated_user)

    assert response.status_code == 200
    assert [tag["title"] for tag in response.json()["tags"]] == ["AI", "Football"]


async def test_get_feed_tags_counts_a_group_as_a_single_item(
    authenticated_user,
    reuters_source,
    ap_source,
    create_news_entry,
    tag_news_entry,
    group_news_entries,
    football_tag,
    ai_tag,
):
    await create_news_entry(reuters_source.id, "ext-1")
    await create_news_entry(ap_source.id, "ext-2")
    await create_news_entry(reuters_source.id, "ext-ai")
    await tag_news_entry("ext-1", football_tag.id)
    await tag_news_entry("ext-2", football_tag.id)
    await tag_news_entry("ext-ai", ai_tag.id)
    await group_news_entries("Shared story", football_tag.id, ["ext-1", "ext-2"])

    response = await get_feed_tags(user=authenticated_user)

    assert response.status_code == 200
    titles = {tag["title"] for tag in response.json()["tags"]}
    assert titles == {"Football", "AI"}


async def test_get_news_filters_by_tag_id_matching_standalone_entries(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
    ai_tag,
):
    await create_news_entry(reuters_source.id, "ext-football")
    await create_news_entry(reuters_source.id, "ext-ai")
    await tag_news_entry("ext-football", football_tag.id)
    await tag_news_entry("ext-ai", ai_tag.id)

    response = await get_news(
        params={"tag_id": football_tag.id}, user=authenticated_user
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == ["ext-football"]
    assert body["pagination"]["total"] == 1


async def test_get_news_filters_by_tag_id_matching_grouped_entries(
    authenticated_user,
    reuters_source,
    ap_source,
    create_news_entry,
    tag_news_entry,
    group_news_entries,
    football_tag,
    ai_tag,
):
    await create_news_entry(reuters_source.id, "ext-1")
    await create_news_entry(ap_source.id, "ext-2")
    await create_news_entry(reuters_source.id, "ext-ai")
    await tag_news_entry("ext-1", football_tag.id)
    await tag_news_entry("ext-2", football_tag.id)
    await tag_news_entry("ext-ai", ai_tag.id)
    await group_news_entries("Shared story", football_tag.id, ["ext-1", "ext-2"])

    response = await get_news(
        params={"tag_id": football_tag.id}, user=authenticated_user
    )

    assert response.status_code == 200
    body = response.json()
    assert body["pagination"]["total"] == 1
    [item] = body["items"]
    assert item["type"] == "group"
    assert {entry["external_id"] for entry in item["entries"]} == {"ext-1", "ext-2"}


async def test_get_news_with_tag_id_matching_nothing_returns_empty_page(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
    ai_tag,
):
    await create_news_entry(reuters_source.id, "ext-football")
    await tag_news_entry("ext-football", football_tag.id)

    response = await get_news(params={"tag_id": ai_tag.id}, user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["pagination"]["total"] == 0


async def test_get_news_without_tag_id_returns_every_tagged_entry(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
    ai_tag,
):
    await create_news_entry(reuters_source.id, "ext-football")
    await create_news_entry(reuters_source.id, "ext-ai")
    await tag_news_entry("ext-football", football_tag.id)
    await tag_news_entry("ext-ai", ai_tag.id)

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert {item["external_id"] for item in body["items"]} == {"ext-football", "ext-ai"}


async def test_get_news_tag_id_filter_respects_pagination(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    for i in range(3):
        await create_news_entry(
            reuters_source.id, f"ext-{i}", pub_date=f"2024-01-0{i + 1}T10:00:00Z"
        )
        await tag_news_entry(f"ext-{i}", football_tag.id)

    response = await get_news(
        params={"tag_id": football_tag.id, "limit": 1, "offset": 1},
        user=authenticated_user,
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 1
    assert body["pagination"] == {"total": 3, "limit": 1, "offset": 1}


async def test_get_news_reports_is_paywalled_for_standalone_entries(
    authenticated_user,
    reuters_source,
    paywalled_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-free")
    await create_news_entry(paywalled_source.id, "ext-paywalled")
    await tag_news_entry("ext-free", football_tag.id)
    await tag_news_entry("ext-paywalled", football_tag.id)

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    is_paywalled_by_external_id = {
        item["external_id"]: item["is_paywalled"] for item in body["items"]
    }
    assert is_paywalled_by_external_id == {"ext-free": False, "ext-paywalled": True}


async def test_get_news_reports_is_paywalled_for_entries_within_a_group(
    authenticated_user,
    reuters_source,
    paywalled_source,
    create_news_entry,
    tag_news_entry,
    group_news_entries,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-free")
    await create_news_entry(paywalled_source.id, "ext-paywalled")
    await tag_news_entry("ext-free", football_tag.id)
    await tag_news_entry("ext-paywalled", football_tag.id)
    await group_news_entries(
        "Shared story", football_tag.id, ["ext-free", "ext-paywalled"]
    )

    response = await get_news(user=authenticated_user)

    [item] = response.json()["items"]
    is_paywalled_by_external_id = {
        entry["external_id"]: entry["is_paywalled"] for entry in item["entries"]
    }
    assert is_paywalled_by_external_id == {"ext-free": False, "ext-paywalled": True}


@pytest.fixture
async def hides_paywalled(authenticated_user, db_session):
    """The reader has saved "Hide paywalled" (`users.hide_paywalled`)."""
    await update_user_feed_settings(
        authenticated_user.id, db_session, hide_paywalled=True
    )


async def test_get_news_excludes_a_fully_paywalled_standalone_entry_when_hidden(
    authenticated_user,
    hides_paywalled,
    reuters_source,
    paywalled_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-free")
    await create_news_entry(paywalled_source.id, "ext-paywalled")
    await tag_news_entry("ext-free", football_tag.id)
    await tag_news_entry("ext-paywalled", football_tag.id)

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == ["ext-free"]
    assert body["pagination"]["total"] == 1


async def test_get_news_excludes_a_fully_paywalled_group_when_hidden(
    authenticated_user,
    hides_paywalled,
    paywalled_source,
    create_news_entry,
    tag_news_entry,
    group_news_entries,
    football_tag,
):
    await create_news_entry(paywalled_source.id, "ext-1")
    await create_news_entry(paywalled_source.id, "ext-2")
    await tag_news_entry("ext-1", football_tag.id)
    await tag_news_entry("ext-2", football_tag.id)
    await group_news_entries("Shared story", football_tag.id, ["ext-1", "ext-2"])

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["pagination"]["total"] == 0


async def test_get_news_keeps_a_mixed_group_but_drops_its_paywalled_entries(
    authenticated_user,
    hides_paywalled,
    reuters_source,
    paywalled_source,
    create_news_entry,
    tag_news_entry,
    group_news_entries,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-free")
    await create_news_entry(paywalled_source.id, "ext-paywalled")
    await tag_news_entry("ext-free", football_tag.id)
    await tag_news_entry("ext-paywalled", football_tag.id)
    await group_news_entries(
        "Shared story", football_tag.id, ["ext-free", "ext-paywalled"]
    )

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert body["pagination"]["total"] == 1
    [item] = body["items"]
    assert item["type"] == "group"
    assert [entry["external_id"] for entry in item["entries"]] == ["ext-free"]


async def test_get_news_pagination_total_matches_filtered_results_not_raw_count(
    authenticated_user,
    hides_paywalled,
    reuters_source,
    paywalled_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-free-1")
    await create_news_entry(reuters_source.id, "ext-free-2")
    await create_news_entry(paywalled_source.id, "ext-paywalled")
    for external_id in ("ext-free-1", "ext-free-2", "ext-paywalled"):
        await tag_news_entry(external_id, football_tag.id)

    response = await get_news(
        params={"limit": 1, "offset": 0},
        user=authenticated_user,
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 1
    assert body["pagination"]["total"] == 2


async def test_get_news_includes_paywalled_content_by_default(
    authenticated_user,
    paywalled_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    await create_news_entry(paywalled_source.id, "ext-paywalled")
    await tag_news_entry("ext-paywalled", football_tag.id)

    response = await get_news(user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == ["ext-paywalled"]


async def test_get_news_ignores_the_removed_hide_paywalled_query_param(
    authenticated_user,
    paywalled_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    await create_news_entry(paywalled_source.id, "ext-paywalled")
    await tag_news_entry("ext-paywalled", football_tag.id)

    response = await get_news(params={"hide_paywalled": True}, user=authenticated_user)

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == ["ext-paywalled"]


@pytest.fixture
def link_entities(db_session):
    """Factory: link the entry (looked up by `external_id`) to entities with
    these names, creating them as needed. Returns {name: entity id}."""

    async def _link_entities(external_id: str, names: list[str]) -> dict[str, str]:
        [entry_id] = await select_news_entry_ids_by_external_ids(
            [external_id], db_session
        )
        ids = await get_or_create_entities(names, db_session)
        await link_entities_to_news_entry(entry_id, list(ids.values()), db_session)
        return ids

    return _link_entities


@pytest.fixture
def set_entity_rule(db_session, authenticated_user):
    """Factory: store `authenticated_user`'s rule for an entity."""

    async def _set_entity_rule(entity_id: str, rule: EntityRule) -> None:
        await upsert_entity_preference(
            authenticated_user.id, entity_id, rule, db_session
        )

    return _set_entity_rule


async def test_get_news_returns_empty_entities_for_an_entry_without_entities(
    authenticated_user, reuters_source, create_news_entry, tag_news_entry, football_tag
):
    await create_news_entry(reuters_source.id, "ext-1")
    await tag_news_entry("ext-1", football_tag.id)

    response = await get_news(user=authenticated_user)

    [item] = response.json()["items"]
    assert item["entities"] == []


async def test_get_news_returns_entities_sorted_by_name_with_null_rules(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    link_entities,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-1")
    await tag_news_entry("ext-1", football_tag.id)
    ids = await link_entities("ext-1", ["NATO", "Brexit"])

    response = await get_news(user=authenticated_user)

    [item] = response.json()["items"]
    assert item["entities"] == [
        {"id": ids["Brexit"], "name": "Brexit", "rule": None},
        {"id": ids["NATO"], "name": "NATO", "rule": None},
    ]


@pytest.mark.parametrize("rule", [EntityRule.FOLLOW, EntityRule.LESS])
async def test_get_news_returns_the_readers_rule_for_each_entity(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    link_entities,
    set_entity_rule,
    football_tag,
    rule,
):
    await create_news_entry(reuters_source.id, "ext-1")
    await tag_news_entry("ext-1", football_tag.id)
    ids = await link_entities("ext-1", ["NATO", "Brexit"])
    await set_entity_rule(ids["NATO"], rule)

    response = await get_news(user=authenticated_user)

    [item] = response.json()["items"]
    rules = {entity["name"]: entity["rule"] for entity in item["entities"]}
    assert rules == {"Brexit": None, "NATO": rule.value}


async def test_get_news_returns_entities_for_entries_within_a_group(
    authenticated_user,
    reuters_source,
    ap_source,
    create_news_entry,
    tag_news_entry,
    group_news_entries,
    link_entities,
    set_entity_rule,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-1")
    await create_news_entry(ap_source.id, "ext-2")
    await tag_news_entry("ext-1", football_tag.id)
    await tag_news_entry("ext-2", football_tag.id)
    await group_news_entries("A story", football_tag.id, ["ext-1", "ext-2"])
    ids = await link_entities("ext-1", ["NATO"])
    await set_entity_rule(ids["NATO"], EntityRule.FOLLOW)

    response = await get_news(user=authenticated_user)

    [group] = response.json()["items"]
    entities_by_entry = {
        entry["external_id"]: entry["entities"] for entry in group["entries"]
    }
    assert entities_by_entry == {
        "ext-1": [{"id": ids["NATO"], "name": "NATO", "rule": "follow"}],
        "ext-2": [],
    }


async def _count_queries_for_get_news(user: User) -> int:
    """Statements the app runs to serve one `GET /news`. The cache refresh
    and a warm-up request happen first, outside the count, so connection
    setup never lands in it."""
    async with SessionLocal() as db:
        await insert_missing_story_updates(db)
        await refresh_feed_cache_for_user(user.id, db)
    await get_news()

    statements: list[str] = []

    def _record(_conn, _cursor, statement, *_args):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", _record)
    try:
        response = await get_news()
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", _record)
    assert response.status_code == 200
    return len(statements)


async def test_get_news_loads_entities_without_a_query_per_item(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    link_entities,
    set_entity_rule,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-1")
    await tag_news_entry("ext-1", football_tag.id)
    ids = await link_entities("ext-1", ["NATO"])
    await set_entity_rule(ids["NATO"], EntityRule.FOLLOW)
    one_item = await _count_queries_for_get_news(authenticated_user)

    for external_id in ("ext-2", "ext-3", "ext-4"):
        await create_news_entry(reuters_source.id, external_id)
        await tag_news_entry(external_id, football_tag.id)
        await link_entities(external_id, ["NATO", f"Entity {external_id}"])
    four_items = await _count_queries_for_get_news(authenticated_user)

    assert four_items == one_item


async def test_get_news_marks_items_that_are_part_of_a_bigger_story(
    authenticated_user,
    db_session,
    reuters_source,
    ap_source,
    create_news_entry,
    tag_news_entry,
    group_news_entries,
    football_tag,
):
    # One story, three updates: an early lone article, a group, a late one.
    for external_id, pub_date in [
        ("ext-early", "2024-01-01T08:00:00Z"),
        ("ext-1", "2024-01-01T10:00:00Z"),
        ("ext-2", "2024-01-01T10:30:00Z"),
        ("ext-late", "2024-01-01T12:00:00Z"),
    ]:
        await create_news_entry(
            reuters_source.id if external_id != "ext-2" else ap_source.id,
            external_id,
            title=f"Title {external_id}",
            pub_date=pub_date,
        )
        await tag_news_entry(external_id, football_tag.id)
    [early, late] = [
        (await select_news_entry_ids_by_external_ids([e], db_session))[0]
        for e in ("ext-early", "ext-late")
    ]
    for entry_id in (early, late):
        await upsert_standalone_story_update(entry_id, football_tag.id, db_session)
    group = await group_news_entries(
        "Final played", football_tag.id, ["ext-1", "ext-2"]
    )
    await merge_stories(early, [group, late], db_session)
    await update_story_title(early, "Cup final", db_session)

    response = await get_news(user=authenticated_user)

    items = {
        item.get("external_id") or item["id"]: item for item in response.json()["items"]
    }
    late_story = items["ext-late"]["story"]
    assert late_story["id"] == early
    assert late_story["title"] == "Cup final"
    assert late_story["update_count"] == 3
    assert [u["headline"] for u in late_story["earlier_updates"]] == [
        "Final played",
        "Title ext-early",
    ]
    group_story = items[group]["story"]
    assert [u["id"] for u in group_story["earlier_updates"]] == [early]
    # The first update has nothing earlier but is still part of the story.
    assert items["ext-early"]["story"]["earlier_updates"] == []


@pytest.fixture
def flag_breaking(db_session):
    """Marks the story update of these entries (by external_id) breaking,
    as `flag-breaking-updates` would."""

    async def _flag(external_ids: list[str], tag_id: str) -> None:
        entry_ids = await select_news_entry_ids_by_external_ids(
            external_ids, db_session
        )
        for entry_id in entry_ids:
            await upsert_standalone_story_update(entry_id, tag_id, db_session)
        update_ids = [
            await db_session.scalar(
                select(NewsEntryModel.story_update_id).where(
                    NewsEntryModel.id == entry_id
                )
            )
            for entry_id in entry_ids
        ]
        await update_breaking_verdicts(
            dict.fromkeys(update_ids, True), datetime.now(UTC), db_session
        )

    return _flag


def _hours_ago(hours: float) -> str:
    return (datetime.now(UTC) - timedelta(hours=hours)).isoformat()


async def test_get_news_marks_and_lifts_a_breaking_item(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
    flag_breaking,
):
    await create_news_entry(reuters_source.id, "ext-quake", pub_date=_hours_ago(6))
    await create_news_entry(reuters_source.id, "ext-fresh", pub_date=_hours_ago(0.5))
    await tag_news_entry("ext-quake", football_tag.id)
    await tag_news_entry("ext-fresh", football_tag.id)
    await flag_breaking(["ext-quake"], football_tag.id)

    response = await get_news(user=authenticated_user)

    items = response.json()["items"]
    assert [(i["external_id"], i["is_breaking"]) for i in items] == [
        ("ext-quake", True),
        ("ext-fresh", False),
    ]


async def test_get_news_marks_a_breaking_group(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    group_news_entries,
    football_tag,
    db_session,
):
    for external_id in ("ext-q1", "ext-q2"):
        await create_news_entry(reuters_source.id, external_id, pub_date=_hours_ago(2))
        await tag_news_entry(external_id, football_tag.id)
    update_id = await group_news_entries(
        "Earthquake in Turkey", football_tag.id, ["ext-q1", "ext-q2"]
    )
    await update_breaking_verdicts({update_id: True}, datetime.now(UTC), db_session)

    response = await get_news(user=authenticated_user)

    [item] = response.json()["items"]
    assert (item["type"], item["is_breaking"]) == ("group", True)


async def test_get_news_shows_nothing_as_breaking_when_the_reader_opted_out(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
    flag_breaking,
    db_session,
):
    await create_news_entry(reuters_source.id, "ext-quake", pub_date=_hours_ago(6))
    await create_news_entry(reuters_source.id, "ext-fresh", pub_date=_hours_ago(0.5))
    await tag_news_entry("ext-quake", football_tag.id)
    await tag_news_entry("ext-fresh", football_tag.id)
    await flag_breaking(["ext-quake"], football_tag.id)
    await update_user_feed_settings(
        authenticated_user.id, db_session, include_breaking_news=False
    )

    response = await get_news(user=authenticated_user)

    items = response.json()["items"]
    assert [(i["external_id"], i["is_breaking"]) for i in items] == [
        ("ext-fresh", False),
        ("ext-quake", False),
    ]
