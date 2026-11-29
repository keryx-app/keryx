"""Integration tests for `GET /entities?q=` (routers/entities). Real ASGI app
+ real Postgres (see tests/integration/api/conftest.py for
`authenticated_user`). `db_session` clears entities, news entries and their
links before and after each test."""

from datetime import UTC, datetime

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from api.domains.news.crud.entries import insert_news_entries
from api.domains.news.crud.entry_entities import link_entities_to_news_entry
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.taxonomy.crud.entities import get_or_create_entities
from api.main import app
from infrastructure.models.news import FeedType, NewsEntryModel

ENTITIES_URL = "/entities"


async def search(params: dict[str, str] | None = None) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(ENTITIES_URL, params=params)


@pytest.fixture
async def entities_with_articles(db_session):
    """Creates one entity per name, linked to that many news entries.
    Returns {name: entity id}."""
    news_source = await insert_news_source("Test Source", False, db_session)
    feed = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )

    async def _create(counts: dict[str, int]) -> dict[str, str]:
        ids = await get_or_create_entities(list(counts), db_session)
        for name, count in counts.items():
            for n in range(count):
                external_id = f"{name}-{n}"
                await insert_news_entries(
                    [
                        NewsItem(
                            title=f"{name} story {n}",
                            link=f"https://example.com/{external_id}",
                            pub_date=datetime(2026, 1, 1, tzinfo=UTC),
                            external_id=external_id,
                        )
                    ],
                    feed.id,
                    db_session,
                )
                entry_id = (
                    await db_session.execute(
                        select(NewsEntryModel.id).where(
                            NewsEntryModel.external_id == external_id
                        )
                    )
                ).scalar_one()
                await link_entities_to_news_entry(entry_id, [ids[name]], db_session)
        return ids

    return _create


# --- auth -----------------------------------------------------------------


async def test_search_returns_401_when_unauthenticated(db_session):
    assert (await search({"q": "nat"})).status_code == 401


# --- validation -------------------------------------------------------------


@pytest.mark.parametrize("params", [None, {"q": ""}, {"q": "n"}, {"q": "x" * 101}])
async def test_search_returns_422_for_a_q_outside_2_to_100_characters(
    authenticated_user, params
):
    assert (await search(params)).status_code == 422


# --- matching ---------------------------------------------------------------


async def test_search_returns_entities_whose_name_starts_with_q(
    authenticated_user, entities_with_articles
):
    ids = await entities_with_articles({"NATO": 2, "Senate": 1})

    response = await search({"q": "na"})

    assert response.status_code == 200
    assert response.json() == {
        "entities": [{"id": ids["NATO"], "name": "NATO", "article_count": 2}]
    }


async def test_search_does_not_match_inside_a_name(
    authenticated_user, entities_with_articles
):
    await entities_with_articles({"Senate": 1})

    response = await search({"q": "na"})

    assert response.json() == {"entities": []}


async def test_search_ignores_case(authenticated_user, entities_with_articles):
    ids = await entities_with_articles({"NATO": 1})

    for q in ("nat", "NAT", "nAt"):
        body = (await search({"q": q})).json()
        assert [e["id"] for e in body["entities"]] == [ids["NATO"]], q


# --- ordering and limit -----------------------------------------------------


async def test_search_orders_by_article_count(
    authenticated_user, entities_with_articles
):
    await entities_with_articles({"Nature": 1, "NATO": 3, "National Guard": 2})

    body = (await search({"q": "nat"})).json()

    assert [(e["name"], e["article_count"]) for e in body["entities"]] == [
        ("NATO", 3),
        ("National Guard", 2),
        ("Nature", 1),
    ]


async def test_search_returns_at_most_ten_entities(
    authenticated_user, entities_with_articles
):
    await entities_with_articles({f"Name {n:02d}": 1 for n in range(12)})

    body = (await search({"q": "name"})).json()

    assert [e["name"] for e in body["entities"]] == [f"Name {n:02d}" for n in range(10)]
