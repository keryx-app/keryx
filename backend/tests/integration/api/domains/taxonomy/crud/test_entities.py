"""Integration tests for the entity catalog crud
(api/domains/taxonomy/crud/entities.py) and the case-insensitive uniqueness of
`entities.name`.

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so the `lower(name)` unique index from
migration `6152733c8130` -- and the real ON CONFLICT behaviour -- is exercised
rather than assumed via a mock.
"""

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from api.domains.taxonomy.crud.entities import (
    get_or_create_entities,
    select_entity_exists,
)
from infrastructure.models.news import (
    Entity,
)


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


async def test_select_entity_exists_is_true_for_a_stored_entity(db_session):
    ids = await get_or_create_entities(["NATO"], db_session)

    assert await select_entity_exists(ids["NATO"], db_session) is True


async def test_select_entity_exists_is_false_for_an_unknown_id(db_session):
    assert await select_entity_exists("no-such-entity", db_session) is False
