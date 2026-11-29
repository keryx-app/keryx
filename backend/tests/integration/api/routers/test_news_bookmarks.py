"""Integration tests for `POST` / `DELETE /news/{news_entry_id}/bookmarks`
and `GET /news/bookmarks` (routers/news).

Real ASGI app + real Postgres (see tests/integration/api/conftest.py for the
`authenticated_user` and `superuser` fixtures). Covers auth, the idempotent
add/remove paths, the unknown-entry 404, and the listing schema --
behaviour that spans router, service, crud, and the `bookmarks` unique
constraint.
"""

from datetime import UTC, datetime

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from api.domains.engagement.crud.bookmarks import insert_bookmark, select_bookmark
from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.entry_entities import link_entities_to_news_entry
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.taxonomy.crud.entities import get_or_create_entities
from api.domains.users.crud.entity_preferences import upsert_entity_preference
from api.main import app
from infrastructure.models.news import FeedType
from infrastructure.models.user import EntityRule


async def post_bookmark(entry_id: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(f"/news/{entry_id}/bookmarks")


async def delete_bookmark_via_api(entry_id: str) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.delete(f"/news/{entry_id}/bookmarks")


@pytest.fixture
async def entry_id(db_session) -> str:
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
    [created_id] = await select_news_entry_ids_by_external_ids(["ext-1"], db_session)
    return created_id


async def test_returns_401_when_unauthenticated(entry_id):
    response = await post_bookmark(entry_id)
    assert response.status_code == 401


async def test_creates_a_bookmark(authenticated_user, entry_id):
    response = await post_bookmark(entry_id)

    assert response.status_code == 201
    assert response.json() == {"news_entry_id": entry_id}


async def test_creating_the_same_bookmark_twice_is_idempotent(
    authenticated_user, entry_id
):
    await post_bookmark(entry_id)

    response = await post_bookmark(entry_id)

    assert response.status_code == 201
    assert response.json() == {"news_entry_id": entry_id}


async def test_create_returns_404_for_unknown_news_entry(authenticated_user):
    response = await post_bookmark("00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404


async def test_delete_removes_an_existing_bookmark(authenticated_user, entry_id):
    await post_bookmark(entry_id)

    response = await delete_bookmark_via_api(entry_id)

    assert response.status_code == 204


async def test_delete_is_idempotent_when_no_bookmark_exists(
    authenticated_user, entry_id
):
    response = await delete_bookmark_via_api(entry_id)

    assert response.status_code == 204


async def test_delete_returns_401_when_unauthenticated(entry_id):
    response = await delete_bookmark_via_api(entry_id)

    assert response.status_code == 401


async def test_delete_returns_404_for_unknown_news_entry(authenticated_user):
    response = await delete_bookmark_via_api("00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404


async def test_delete_only_removes_the_callers_own_bookmark(
    db_session, authenticated_user, superuser, entry_id
):
    await insert_bookmark(superuser.id, entry_id, db_session)
    await post_bookmark(entry_id)

    await delete_bookmark_via_api(entry_id)

    assert await select_bookmark(superuser.id, entry_id, db_session) is not None


NEWS_BOOKMARKS_URL = "/news/bookmarks"


async def get_bookmarks(params: dict | None = None) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(NEWS_BOOKMARKS_URL, params=params)


async def test_list_returns_401_when_unauthenticated():
    response = await get_bookmarks()
    assert response.status_code == 401


async def test_list_returns_empty_page_when_nothing_bookmarked(authenticated_user):
    response = await get_bookmarks()

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["pagination"] == {"total": 0, "limit": 20, "offset": 0}


async def test_list_returns_a_bookmarked_entry_as_a_standalone_entry_item(
    authenticated_user, entry_id
):
    await post_bookmark(entry_id)

    response = await get_bookmarks()

    assert response.status_code == 200
    [item] = response.json()["items"]
    assert item["type"] == "entry"
    assert item["id"] == entry_id
    assert item["external_id"] == "ext-1"


async def test_list_excludes_entries_that_are_not_bookmarked(
    authenticated_user, db_session
):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="Not bookmarked",
                link="https://example.com/not-bookmarked",
                pub_date=datetime(2024, 1, 1, tzinfo=UTC),
                external_id="ext-not-bookmarked",
            )
        ],
        source.id,
        db_session,
    )

    response = await get_bookmarks()

    assert response.status_code == 200
    assert response.json()["items"] == []


async def test_list_orders_by_most_recently_bookmarked_first(
    authenticated_user, db_session
):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="First",
                link="https://example.com/first",
                pub_date=datetime(2024, 1, 1, tzinfo=UTC),
                external_id="ext-first",
            ),
            NewsItem(
                title="Second",
                link="https://example.com/second",
                pub_date=datetime(2024, 1, 2, tzinfo=UTC),
                external_id="ext-second",
            ),
        ],
        source.id,
        db_session,
    )
    [first_id, second_id] = await select_news_entry_ids_by_external_ids(
        ["ext-first", "ext-second"], db_session
    )
    await post_bookmark(first_id)
    await post_bookmark(second_id)

    response = await get_bookmarks()

    assert [item["id"] for item in response.json()["items"]] == [second_id, first_id]


async def test_list_orders_by_oldest_bookmark_first_when_sort_dir_is_asc(
    authenticated_user, db_session
):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="First",
                link="https://example.com/first",
                pub_date=datetime(2024, 1, 1, tzinfo=UTC),
                external_id="ext-first",
            ),
            NewsItem(
                title="Second",
                link="https://example.com/second",
                pub_date=datetime(2024, 1, 2, tzinfo=UTC),
                external_id="ext-second",
            ),
        ],
        source.id,
        db_session,
    )
    [first_id, second_id] = await select_news_entry_ids_by_external_ids(
        ["ext-first", "ext-second"], db_session
    )
    # "Second" has the newer publish date but is bookmarked first, so it
    # must come first -- proving the sort is by bookmark time, not article
    # date.
    await post_bookmark(second_id)
    await post_bookmark(first_id)

    response = await get_bookmarks({"sort_dir": "asc"})

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [second_id, first_id]


async def test_list_returns_422_for_an_unknown_sort_dir(authenticated_user):
    response = await get_bookmarks({"sort_dir": "sideways"})

    assert response.status_code == 422


async def test_list_pages_through_results_with_limit_and_offset(
    authenticated_user, db_session
):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    items = [
        NewsItem(
            title=f"Title {i}",
            link=f"https://example.com/{i}",
            pub_date=datetime(2024, 1, 1, tzinfo=UTC),
            external_id=f"ext-{i}",
        )
        for i in range(3)
    ]
    await insert_news_entries(items, source.id, db_session)
    entry_ids = await select_news_entry_ids_by_external_ids(
        [f"ext-{i}" for i in range(3)], db_session
    )
    for entry_id_ in entry_ids:
        await post_bookmark(entry_id_)

    response = await get_bookmarks(params={"limit": 1, "offset": 1})

    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 1
    assert body["pagination"] == {"total": 3, "limit": 1, "offset": 1}


async def test_list_only_returns_the_callers_own_bookmarks(
    authenticated_user, superuser, entry_id, db_session
):
    await insert_bookmark(superuser.id, entry_id, db_session)

    response = await get_bookmarks()

    assert response.status_code == 200
    assert response.json()["items"] == []


async def test_list_marks_every_returned_item_as_bookmarked(
    authenticated_user, entry_id
):
    await post_bookmark(entry_id)

    response = await get_bookmarks()

    [item] = response.json()["items"]
    assert item["bookmarked"] is True


async def test_list_returns_empty_entities_for_an_entry_without_entities(
    authenticated_user, entry_id
):
    await post_bookmark(entry_id)

    response = await get_bookmarks()

    [item] = response.json()["items"]
    assert item["entities"] == []


async def test_list_returns_entities_with_a_null_rule_when_none_is_set(
    authenticated_user, entry_id, db_session
):
    ids = await get_or_create_entities(["NATO"], db_session)
    await link_entities_to_news_entry(entry_id, [ids["NATO"]], db_session)
    await post_bookmark(entry_id)

    response = await get_bookmarks()

    [item] = response.json()["items"]
    assert item["entities"] == [{"id": ids["NATO"], "name": "NATO", "rule": None}]


@pytest.mark.parametrize("rule", list(EntityRule))
async def test_list_returns_the_readers_rule_for_each_entity(
    authenticated_user, entry_id, db_session, rule
):
    ids = await get_or_create_entities(["NATO"], db_session)
    await link_entities_to_news_entry(entry_id, [ids["NATO"]], db_session)
    await upsert_entity_preference(authenticated_user.id, ids["NATO"], rule, db_session)
    await post_bookmark(entry_id)

    response = await get_bookmarks()

    [item] = response.json()["items"]
    assert item["entities"] == [{"id": ids["NATO"], "name": "NATO", "rule": rule.value}]
