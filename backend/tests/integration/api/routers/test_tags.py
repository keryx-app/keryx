"""Integration tests for the public `/tags` endpoint (routers/tags).

These use a real ASGI app instance and a real Postgres instance (see
tests/integration/conftest.py) -- no mocking -- since the behavior under test
is the request/response wiring, the eager-loaded category, and the
persistence it triggers.
"""

import httpx
from httpx import ASGITransport, AsyncClient

from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from api.main import app


async def get_tags() -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/tags")


async def test_get_tags_returns_empty_list_when_none_exist(db_session):
    response = await get_tags()

    assert response.status_code == 200
    assert response.json() == {"tags": []}


async def test_get_tags_returns_all_tags_with_category_eager_loaded(db_session):
    sports = await insert_tag_category("Sports", db_session)
    politics = await insert_tag_category("Politics", db_session)
    football = await insert_tag("Football", sports.id, db_session)
    elections = await insert_tag("Elections", politics.id, db_session)

    response = await get_tags()

    assert response.status_code == 200
    body = response.json()
    assert {tag["id"] for tag in body["tags"]} == {football.id, elections.id}
    by_id = {tag["id"]: tag for tag in body["tags"]}
    assert by_id[football.id]["title"] == "Football"
    assert by_id[football.id]["category"] == {"id": sports.id, "name": "Sports"}
    assert by_id[elections.id]["title"] == "Elections"
    assert by_id[elections.id]["category"] == {"id": politics.id, "name": "Politics"}


async def test_post_tag_not_exposed_on_public_router(db_session):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/tags", json={"title": "Football"})

    assert response.status_code == 405
