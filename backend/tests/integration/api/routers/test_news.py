"""Integration tests for the `GET /news` endpoint (routers/news).

These use a real ASGI app instance and a real Postgres instance (see
tests/integration/conftest.py and tests/integration/api/conftest.py for the
`authenticated_user` fixture) -- no mocking -- since the behavior under test
is the request/response wiring, the authentication requirement, and the
filtering/ordering/pagination behavior that spans the router, service, and
crud layers down to the real `news_entries` and `selected_tags` tables.
"""

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_source,
    select_news_entry_ids_by_external_ids,
)
from api.crud.tags import insert_tag, insert_tag_category, set_news_entry_tag
from api.crud.users import select_tags_by_ids, update_user_tags
from api.main import app
from infrastructure.models.news import FeedType

NEWS_URL = "/news"


async def get_news(params: dict | None = None) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(NEWS_URL, params=params)


@pytest.fixture
async def reuters_source(db_session):
    """A persisted `NewsSource` a test can create news entries under."""
    return await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )


@pytest.fixture
async def ap_source(db_session):
    """A second persisted `NewsSource`, distinct from `reuters_source`, so a
    test can assert that a tagged entry is included regardless of which
    source it belongs to -- the endpoint no longer filters by source."""
    return await insert_news_source(
        "AP", "https://example.com/ap.xml", FeedType.RSS, db_session
    )


@pytest.fixture
async def football_tag(db_session):
    """A persisted `Tag` (under a "Sports" category) a test can subscribe the
    `authenticated_user` to."""
    category = await insert_tag_category("Sports", db_session)
    return await insert_tag("Football", category.id, db_session)


@pytest.fixture
async def ai_tag(db_session):
    """A second persisted `Tag` (under a "Technology" category), distinct
    from `football_tag`, so tests can assert that entries tagged with a tag
    the user hasn't selected are excluded."""
    category = await insert_tag_category("Technology", db_session)
    return await insert_tag("AI", category.id, db_session)


@pytest.fixture
def create_news_entry(db_session):
    """Factory fixture for persisting a news entry under a given source, since
    each test needs a different combination of source/external_id/pub_date."""

    async def _create_news_entry(
        source_id: str,
        external_id: str,
        title: str = "A News Title",
        pub_date: str = "Mon, 01 Jan 2024 10:00:00 GMT",
    ):
        item = NewsItem(
            title=title,
            link=f"https://example.com/articles/{external_id}",
            pub_date=pub_date,
            external_id=external_id,
        )
        [created] = await insert_news_entries([item], source_id, db_session)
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
def subscribe_tags(db_session, authenticated_user):
    """Factory fixture for subscribing `authenticated_user` to a set of tags,
    since each test needs a different combination of tags."""

    async def _subscribe_tags(tag_ids: list[str]) -> None:
        tags = await select_tags_by_ids(tag_ids, db_session)
        await update_user_tags(authenticated_user.id, tags, db_session)

    return _subscribe_tags


async def test_get_news_returns_401_when_unauthenticated():
    response = await get_news()

    assert response.status_code == 401


async def test_get_news_returns_empty_page_when_user_has_no_selected_tags(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-1")
    await tag_news_entry("ext-1", football_tag.id)

    response = await get_news()

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["pagination"] == {"total": 0, "limit": 20, "offset": 0}


async def test_get_news_excludes_untagged_entries_even_when_user_has_selected_tags(
    authenticated_user, reuters_source, create_news_entry, subscribe_tags, football_tag
):
    await create_news_entry(reuters_source.id, "ext-untagged")
    await subscribe_tags([football_tag.id])

    response = await get_news()

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["pagination"]["total"] == 0


async def test_get_news_includes_nested_news_source_without_feed_url_or_feed_type(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    subscribe_tags,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-reuters")
    await tag_news_entry("ext-reuters", football_tag.id)
    await subscribe_tags([football_tag.id])

    response = await get_news()

    assert response.status_code == 200
    [item] = response.json()["items"]
    assert item["news_source"] == {
        "id": reuters_source.id,
        "name": "Reuters",
    }


async def test_get_news_includes_tag_and_category_when_entry_is_tagged(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    subscribe_tags,
    football_tag,
):
    await create_news_entry(reuters_source.id, "ext-reuters")
    await tag_news_entry("ext-reuters", football_tag.id)
    await subscribe_tags([football_tag.id])

    response = await get_news()

    assert response.status_code == 200
    [item] = response.json()["items"]
    assert item["tag"] == {
        "id": football_tag.id,
        "title": "Football",
        "category": {"id": football_tag.category_id, "name": "Sports"},
    }


async def test_get_news_excludes_entries_with_unselected_tags(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    subscribe_tags,
    football_tag,
    ai_tag,
):
    await create_news_entry(reuters_source.id, "ext-football")
    await create_news_entry(reuters_source.id, "ext-ai")
    await tag_news_entry("ext-football", football_tag.id)
    await tag_news_entry("ext-ai", ai_tag.id)
    await subscribe_tags([football_tag.id])

    response = await get_news()

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == ["ext-football"]
    assert body["pagination"]["total"] == 1


async def test_get_news_includes_entries_with_any_selected_tag(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    subscribe_tags,
    football_tag,
    ai_tag,
):
    await create_news_entry(reuters_source.id, "ext-football")
    await create_news_entry(reuters_source.id, "ext-ai")
    await tag_news_entry("ext-football", football_tag.id)
    await tag_news_entry("ext-ai", ai_tag.id)
    await subscribe_tags([football_tag.id, ai_tag.id])

    response = await get_news()

    assert response.status_code == 200
    body = response.json()
    assert {item["external_id"] for item in body["items"]} == {
        "ext-football",
        "ext-ai",
    }
    assert body["pagination"]["total"] == 2


async def test_get_news_includes_entries_regardless_of_news_source(
    authenticated_user,
    reuters_source,
    ap_source,
    create_news_entry,
    tag_news_entry,
    subscribe_tags,
    football_tag,
):
    """The endpoint filters by the user's selected tags only -- which news
    source an entry came from no longer matters, unlike before this change."""
    await create_news_entry(ap_source.id, "ext-ap")
    await tag_news_entry("ext-ap", football_tag.id)
    await subscribe_tags([football_tag.id])

    response = await get_news()

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == ["ext-ap"]


async def test_get_news_orders_items_by_date_descending(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    subscribe_tags,
    football_tag,
):
    await create_news_entry(
        reuters_source.id, "ext-oldest", pub_date="Mon, 01 Jan 2024 10:00:00 GMT"
    )
    await create_news_entry(
        reuters_source.id, "ext-newest", pub_date="Wed, 03 Jan 2024 10:00:00 GMT"
    )
    await create_news_entry(
        reuters_source.id, "ext-middle", pub_date="Tue, 02 Jan 2024 10:00:00 GMT"
    )
    for external_id in ("ext-oldest", "ext-newest", "ext-middle"):
        await tag_news_entry(external_id, football_tag.id)
    await subscribe_tags([football_tag.id])

    response = await get_news()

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
    subscribe_tags,
    football_tag,
):
    await create_news_entry(
        reuters_source.id, "ext-oldest", pub_date="Mon, 01 Jan 2024 10:00:00 GMT"
    )
    await create_news_entry(
        reuters_source.id, "ext-newest", pub_date="Wed, 03 Jan 2024 10:00:00 GMT"
    )
    await create_news_entry(
        reuters_source.id, "ext-middle", pub_date="Tue, 02 Jan 2024 10:00:00 GMT"
    )
    for external_id in ("ext-oldest", "ext-newest", "ext-middle"):
        await tag_news_entry(external_id, football_tag.id)
    await subscribe_tags([football_tag.id])

    response = await get_news(params={"limit": 1, "offset": 1})

    assert response.status_code == 200
    body = response.json()
    assert [item["external_id"] for item in body["items"]] == ["ext-middle"]
    assert body["pagination"] == {"total": 3, "limit": 1, "offset": 1}


async def test_get_news_total_reflects_full_count_not_page_size(
    authenticated_user,
    reuters_source,
    create_news_entry,
    tag_news_entry,
    subscribe_tags,
    football_tag,
):
    for i in range(5):
        await create_news_entry(
            reuters_source.id, f"ext-{i}", pub_date=f"2024-01-0{i + 1} 10:00:00+00"
        )
        await tag_news_entry(f"ext-{i}", football_tag.id)
    await subscribe_tags([football_tag.id])

    response = await get_news(params={"limit": 2, "offset": 0})

    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 2
    assert body["pagination"]["total"] == 5


async def test_get_news_with_invalid_limit_returns_422(authenticated_user):
    response = await get_news(params={"limit": 0})

    assert response.status_code == 422


async def test_get_news_with_invalid_offset_returns_422(authenticated_user):
    response = await get_news(params={"offset": -1})

    assert response.status_code == 422
