"""Integration tests for the `/admin/tags` endpoints.

These use a real ASGI app instance and a real Postgres instance (see
tests/integration/conftest.py) -- no mocking -- since the behavior under test
is the request/response wiring, admin-key auth, and the persistence it
triggers.
"""

import httpx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from api.main import app
from infrastructure.models.news import Tag

ADMIN_API_KEY = "test-admin-api-key"
BASE_URL = "/admin/tags"


async def request(
    method: str,
    path: str = "",
    json: dict | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.request(
            method,
            f"{BASE_URL}{path}",
            json=json,
            headers={"X-API-Key": ADMIN_API_KEY} if headers is None else headers,
        )


async def fetch_all(db_session) -> list[Tag]:
    result = await db_session.execute(select(Tag))
    return list(result.scalars().all())


async def test_create_tag_persists_row_and_returns_201(db_session):
    category = await insert_tag_category("Sports", db_session)

    response = await request(
        "POST", json={"title": "Football", "category_id": category.id}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Football"
    assert body["category_id"] == category.id
    assert body["id"]
    rows = await fetch_all(db_session)
    assert len(rows) == 1
    assert rows[0].id == body["id"]


async def test_create_tag_returns_404_when_category_missing(db_session):
    response = await request(
        "POST", json={"title": "Football", "category_id": "does-not-exist"}
    )

    assert response.status_code == 404
    assert await fetch_all(db_session) == []


async def test_create_tag_returns_409_when_title_already_exists(db_session):
    category = await insert_tag_category("Sports", db_session)
    await insert_tag("Football", category.id, db_session)

    response = await request(
        "POST", json={"title": "Football", "category_id": category.id}
    )

    assert response.status_code == 409
    assert len(await fetch_all(db_session)) == 1


async def test_create_tag_returns_401_when_api_key_missing(db_session):
    category = await insert_tag_category("Sports", db_session)

    response = await request(
        "POST", json={"title": "Football", "category_id": category.id}, headers={}
    )

    assert response.status_code == 401
    assert await fetch_all(db_session) == []


async def test_list_tags_returns_empty_list_when_none_exist(db_session):
    response = await request("GET")

    assert response.status_code == 200
    assert response.json() == {"tags": []}


async def test_list_tags_returns_all_created_tags(db_session):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)
    basketball = await insert_tag("Basketball", category.id, db_session)

    response = await request("GET")

    assert response.status_code == 200
    body = response.json()
    assert {t["id"] for t in body["tags"]} == {football.id, basketball.id}


async def test_get_tag_returns_matching_tag(db_session):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)

    response = await request("GET", f"/{football.id}")

    assert response.status_code == 200
    assert response.json() == {
        "id": football.id,
        "title": "Football",
        "category_id": category.id,
    }


async def test_get_tag_returns_404_when_missing(db_session):
    response = await request("GET", "/does-not-exist")

    assert response.status_code == 404


async def test_update_tag_persists_new_title_and_category_and_returns_200(db_session):
    sports = await insert_tag_category("Sports", db_session)
    politics = await insert_tag_category("Politics", db_session)
    football = await insert_tag("Football", sports.id, db_session)

    response = await request(
        "PUT", f"/{football.id}", json={"title": "Soccer", "category_id": politics.id}
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": football.id,
        "title": "Soccer",
        "category_id": politics.id,
    }


async def test_update_tag_returns_404_when_tag_missing(db_session):
    category = await insert_tag_category("Sports", db_session)

    response = await request(
        "PUT", "/does-not-exist", json={"title": "Soccer", "category_id": category.id}
    )

    assert response.status_code == 404


async def test_update_tag_returns_404_when_category_missing(db_session):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)

    response = await request(
        "PUT",
        f"/{football.id}",
        json={"title": "Soccer", "category_id": "does-not-exist"},
    )

    assert response.status_code == 404


async def test_update_tag_returns_409_when_new_title_taken(db_session):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)
    await insert_tag("Soccer", category.id, db_session)

    response = await request(
        "PUT", f"/{football.id}", json={"title": "Soccer", "category_id": category.id}
    )

    assert response.status_code == 409


async def test_delete_tag_removes_row_and_returns_204(db_session):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)

    response = await request("DELETE", f"/{football.id}")

    assert response.status_code == 204
    assert await fetch_all(db_session) == []


async def test_delete_tag_returns_404_when_missing(db_session):
    response = await request("DELETE", "/does-not-exist")

    assert response.status_code == 404
