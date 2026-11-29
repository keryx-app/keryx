"""Integration tests for api/domains/engagement/crud/entity_signals.py against a real
Postgres
instance (KER-197)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from api.domains.engagement.crud.entity_signals import (
    delete_entity_signals_computed_before,
    replace_user_entity_signals,
)
from api.domains.taxonomy.crud.entities import get_or_create_entities
from infrastructure.models.user import UserEntitySignal

RUN = datetime(2026, 11, 25, 3, 0, tzinfo=UTC)


@pytest.fixture
async def entity_ids(db_session) -> dict[str, str]:
    return await get_or_create_entities(["NATO", "EU", "UN"], db_session)


async def _signals(db_session, user_id) -> dict[str, tuple[float, datetime]]:
    result = await db_session.execute(
        select(UserEntitySignal).where(UserEntitySignal.user_id == user_id)
    )
    return {s.entity_id: (s.weight, s.computed_at) for s in result.scalars()}


async def test_replace_writes_the_weights_with_the_run_time(
    db_session, test_user, entity_ids
):
    await replace_user_entity_signals(
        test_user.id, {entity_ids["NATO"]: 0.1, entity_ids["EU"]: 0.05}, RUN, db_session
    )

    assert await _signals(db_session, test_user.id) == {
        entity_ids["NATO"]: (0.1, RUN),
        entity_ids["EU"]: (0.05, RUN),
    }


async def test_replace_drops_the_readers_old_rows(db_session, test_user, entity_ids):
    await replace_user_entity_signals(
        test_user.id, {entity_ids["NATO"]: 0.1, entity_ids["EU"]: 0.05}, RUN, db_session
    )
    later = RUN + timedelta(days=1)

    await replace_user_entity_signals(
        test_user.id, {entity_ids["UN"]: 0.02}, later, db_session
    )

    assert await _signals(db_session, test_user.id) == {entity_ids["UN"]: (0.02, later)}


async def test_replace_with_no_weights_clears_the_reader(
    db_session, test_user, entity_ids
):
    await replace_user_entity_signals(
        test_user.id, {entity_ids["NATO"]: 0.1}, RUN, db_session
    )

    await replace_user_entity_signals(test_user.id, {}, RUN, db_session)

    assert await _signals(db_session, test_user.id) == {}


async def test_replace_leaves_other_readers_alone(
    db_session, test_user, superuser, entity_ids
):
    await replace_user_entity_signals(
        superuser.id, {entity_ids["NATO"]: 0.1}, RUN, db_session
    )

    await replace_user_entity_signals(
        test_user.id, {entity_ids["EU"]: 0.05}, RUN, db_session
    )

    assert await _signals(db_session, superuser.id) == {entity_ids["NATO"]: (0.1, RUN)}


async def test_delete_computed_before_removes_only_older_rows(
    db_session, test_user, superuser, entity_ids
):
    await replace_user_entity_signals(
        superuser.id, {entity_ids["NATO"]: 0.1}, RUN - timedelta(days=1), db_session
    )
    await replace_user_entity_signals(
        test_user.id, {entity_ids["EU"]: 0.05}, RUN, db_session
    )

    deleted = await delete_entity_signals_computed_before(RUN, db_session)

    assert deleted == 1
    assert await _signals(db_session, superuser.id) == {}
    assert await _signals(db_session, test_user.id) == {entity_ids["EU"]: (0.05, RUN)}
