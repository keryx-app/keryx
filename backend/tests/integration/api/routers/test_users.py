"""Integration tests for the `/users/me/tags` endpoints (routers/users_me).

These use a real ASGI app instance and a real Postgres instance (see
tests/integration/conftest.py and tests/integration/api/conftest.py for the
`authenticated_user` fixture) -- no mocking -- since the behavior under test
is the request/response wiring, the authentication requirement, and the
persistence the endpoint triggers.
"""

import httpx
from httpx import ASGITransport, AsyncClient

from api.crud.tags import select_tag_category_by_name
from api.main import app
from api.services.tags import register_tag, register_tag_category

TAGS_URL = "/users/me/tags"


async def get_tags() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(TAGS_URL)


async def put_tags(payload: dict) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.put(TAGS_URL, json=payload)


async def create_tag(db_session, title="Football", category_name="Sports"):
    """Reuses `category_name`'s category if one was already registered in
    this test -- `TagCategory.name` is unique, so a test that creates two
    tags under the same default category (e.g. "Sports") would otherwise hit
    `DuplicateTagCategoryNameError` on the second call."""
    category = await select_tag_category_by_name(category_name, db_session)
    if category is None:
        category = await register_tag_category(category_name, db_session)
    return await register_tag(title, category.id, db_session)


async def test_get_tags_returns_401_when_unauthenticated():
    response = await get_tags()

    assert response.status_code == 401


async def test_put_tags_returns_401_when_unauthenticated():
    response = await put_tags({"tag_ids": []})

    assert response.status_code == 401


async def test_get_tags_returns_empty_list_when_no_selection(
    authenticated_user, db_session
):
    response = await get_tags()

    assert response.status_code == 200
    assert response.json() == {"tags": []}


async def test_get_tags_returns_selected_tags(authenticated_user, db_session):
    football = await create_tag(db_session)
    put_response = await put_tags({"tag_ids": [football.id]})
    assert put_response.status_code == 200

    response = await get_tags()

    assert response.status_code == 200
    body = response.json()
    assert [tag["id"] for tag in body["tags"]] == [football.id]
    assert body["tags"][0]["title"] == "Football"
    assert body["tags"][0]["category"]["name"] == "Sports"


async def test_put_tags_persists_selection_and_returns_200(
    authenticated_user, db_session
):
    football = await create_tag(db_session)
    basketball = await create_tag(
        db_session, title="Basketball", category_name="Sports"
    )

    response = await put_tags({"tag_ids": [football.id, basketball.id]})

    assert response.status_code == 200
    body = response.json()
    assert {tag["id"] for tag in body["tags"]} == {football.id, basketball.id}

    follow_up = await get_tags()
    assert {tag["id"] for tag in follow_up.json()["tags"]} == {
        football.id,
        basketball.id,
    }


async def test_put_tags_replaces_previous_selection(authenticated_user, db_session):
    football = await create_tag(db_session)
    basketball = await create_tag(
        db_session, title="Basketball", category_name="Sports"
    )
    first_response = await put_tags({"tag_ids": [football.id]})
    assert first_response.status_code == 200

    response = await put_tags({"tag_ids": [basketball.id]})

    assert response.status_code == 200
    assert {tag["id"] for tag in response.json()["tags"]} == {basketball.id}

    follow_up = await get_tags()
    assert {tag["id"] for tag in follow_up.json()["tags"]} == {basketball.id}


async def test_put_tags_with_empty_list_clears_selection(
    authenticated_user, db_session
):
    football = await create_tag(db_session)
    first_response = await put_tags({"tag_ids": [football.id]})
    assert first_response.status_code == 200

    response = await put_tags({"tag_ids": []})

    assert response.status_code == 200
    assert response.json() == {"tags": []}


async def test_put_tags_with_invalid_payload_returns_422(authenticated_user):
    response = await put_tags({"tag_ids": "not-a-list"})

    assert response.status_code == 422


async def test_put_tags_with_unknown_id_returns_400_and_leaves_selection(
    authenticated_user, db_session
):
    football = await create_tag(db_session)
    first_response = await put_tags({"tag_ids": [football.id]})
    assert first_response.status_code == 200

    response = await put_tags({"tag_ids": ["does-not-exist"]})

    assert response.status_code == 400
    assert "does-not-exist" in response.json()["detail"]

    follow_up = await get_tags()
    assert [tag["id"] for tag in follow_up.json()["tags"]] == [football.id]
