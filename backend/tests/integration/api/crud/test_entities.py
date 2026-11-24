"""Integration tests for `api/crud/entities.py` and the case-insensitive
uniqueness of `entities.name`.

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so the `lower(name)` unique index from
migration `6152733c8130` -- and the real ON CONFLICT / GROUP BY behaviour of
the crud functions -- is exercised for real rather than assumed via a mock.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from api.crud.entities import (
    get_or_create_entities,
    link_entities_to_news_entry,
    select_entity_exists,
    select_entity_names_by_link_count,
)
from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
)
from infrastructure.models.news import (
    Entity,
    FeedType,
    NewsEntryModel,
    news_entry_entities,
)


@pytest.fixture
async def feed_id(db_session) -> str:
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    return source.id


async def _make_news_entry(db_session, feed_id: str, external_id: str) -> str:
    """Persists one news entry and returns its id -- Task 2's tests link
    entities to it."""
    await insert_news_entries(
        [
            NewsItem(
                title="A News Title",
                link=f"https://example.com/{external_id}",
                pub_date=datetime(2024, 1, 1, tzinfo=UTC),
                external_id=external_id,
            )
        ],
        feed_id,
        db_session,
    )
    result = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.external_id == external_id)
    )
    return result.scalar_one()


async def test_entities_name_is_case_insensitively_unique(db_session):
    db_session.add(Entity(name="Manchester United"))
    await db_session.commit()

    db_session.add(Entity(name="manchester united"))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_get_or_create_entities_creates_missing_rows(db_session):
    result = await get_or_create_entities(["Formula 1", "Kimi Antonelli"], db_session)

    assert set(result) == {"Formula 1", "Kimi Antonelli"}
    names = (
        (await db_session.execute(select(Entity.name).order_by(Entity.name)))
        .scalars()
        .all()
    )
    assert names == ["Formula 1", "Kimi Antonelli"]


async def test_get_or_create_entities_reuses_existing_row_case_insensitively(
    db_session,
):
    existing = Entity(name="Manchester United")
    db_session.add(existing)
    await db_session.commit()

    result = await get_or_create_entities(["manchester united"], db_session)

    assert result == {"manchester united": existing.id}
    count = (
        await db_session.execute(select(func.count()).select_from(Entity))
    ).scalar_one()
    assert count == 1


async def test_get_or_create_entities_dedupes_input_case_insensitively(db_session):
    result = await get_or_create_entities(["NATO", "nato"], db_session)

    assert len(result) == 2  # both input spellings map...
    assert len(set(result.values())) == 1  # ...to the same single row
    count = (
        await db_session.execute(select(func.count()).select_from(Entity))
    ).scalar_one()
    assert count == 1


async def test_get_or_create_entities_returns_empty_for_empty_input(db_session):
    assert await get_or_create_entities([], db_session) == {}


async def test_link_entities_to_news_entry_is_idempotent(db_session, feed_id):
    entry_id = await _make_news_entry(db_session, feed_id, "ext-link-1")
    ids = list(
        (await get_or_create_entities(["Greenland", "Denmark"], db_session)).values()
    )

    await link_entities_to_news_entry(entry_id, ids, db_session)
    await link_entities_to_news_entry(entry_id, ids, db_session)

    count = (
        await db_session.execute(
            select(func.count())
            .select_from(news_entry_entities)
            .where(news_entry_entities.c.news_entry_id == entry_id)
        )
    ).scalar_one()
    assert count == 2


async def test_select_entity_names_by_link_count_orders_by_link_count(
    db_session, feed_id
):
    entry_a = await _make_news_entry(db_session, feed_id, "ext-a")
    entry_b = await _make_news_entry(db_session, feed_id, "ext-b")
    ids = await get_or_create_entities(["Popular", "Middling", "Lonely"], db_session)

    await link_entities_to_news_entry(
        entry_a, [ids["Popular"], ids["Middling"]], db_session
    )
    await link_entities_to_news_entry(entry_b, [ids["Popular"]], db_session)

    names = await select_entity_names_by_link_count(10, db_session)
    assert names == ["Popular", "Middling", "Lonely"]

    assert await select_entity_names_by_link_count(1, db_session) == ["Popular"]


async def test_select_entity_exists_is_true_for_a_stored_entity(db_session):
    ids = await get_or_create_entities(["NATO"], db_session)

    assert await select_entity_exists(ids["NATO"], db_session) is True


async def test_select_entity_exists_is_false_for_an_unknown_id(db_session):
    assert await select_entity_exists("no-such-entity", db_session) is False
