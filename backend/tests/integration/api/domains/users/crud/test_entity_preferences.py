"""Integration tests for `api/domains/users/crud/entity_preferences.py` against a real
Postgres instance -- the upsert relies on ON CONFLICT against the
`(user_id, entity_id)` primary key, which only a real database enforces. See
`tests/integration/api/conftest.py` for the persisted `test_user` fixture.
"""

import uuid

import pytest
from sqlalchemy import delete

from api.domains.taxonomy.crud.entities import get_or_create_entities
from api.domains.users.crud.entity_preferences import (
    delete_entity_preference,
    select_entity_preference,
    select_entity_preferences,
    select_muted_entity_ids,
    upsert_entity_preference,
)
from infrastructure.models.user import EntityRule, User


@pytest.fixture
async def entity_ids(db_session) -> dict[str, str]:
    return await get_or_create_entities(["NATO", "apple", "Brexit"], db_session)


@pytest.fixture
async def other_user_id(db_session):
    user = User(
        email=f"other-{uuid.uuid4()}@example.com",
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    uid = user.id
    yield uid
    await db_session.rollback()
    await db_session.execute(delete(User).where(User.id == uid))
    await db_session.commit()


async def test_a_reader_with_no_rules_gets_an_empty_list(db_session, test_user):
    assert await select_entity_preferences(test_user.id, db_session) == []


async def test_upsert_creates_a_rule(db_session, test_user, entity_ids):
    await upsert_entity_preference(
        test_user.id, entity_ids["NATO"], EntityRule.FOLLOW, db_session
    )

    [preference] = await select_entity_preferences(test_user.id, db_session)
    assert preference.entity_id == entity_ids["NATO"]
    assert preference.entity_name == "NATO"
    assert preference.rule == EntityRule.FOLLOW
    assert preference.updated_at == preference.created_at


async def test_upsert_changes_an_existing_rule(db_session, test_user, entity_ids):
    await upsert_entity_preference(
        test_user.id, entity_ids["NATO"], EntityRule.FOLLOW, db_session
    )
    [before] = await select_entity_preferences(test_user.id, db_session)

    await upsert_entity_preference(
        test_user.id, entity_ids["NATO"], EntityRule.MUTE, db_session
    )

    [after] = await select_entity_preferences(test_user.id, db_session)
    assert after.rule == EntityRule.MUTE
    assert after.created_at == before.created_at
    assert after.updated_at > before.updated_at


async def test_listing_returns_every_rule_newest_first(
    db_session, test_user, entity_ids
):
    await upsert_entity_preference(
        test_user.id, entity_ids["NATO"], EntityRule.FOLLOW, db_session
    )
    await upsert_entity_preference(
        test_user.id, entity_ids["apple"], EntityRule.LESS, db_session
    )
    await upsert_entity_preference(
        test_user.id, entity_ids["Brexit"], EntityRule.MUTE, db_session
    )

    preferences = await select_entity_preferences(test_user.id, db_session)

    assert [(p.entity_name, p.rule) for p in preferences] == [
        ("Brexit", EntityRule.MUTE),
        ("apple", EntityRule.LESS),
        ("NATO", EntityRule.FOLLOW),
    ]


async def test_changing_a_rule_moves_it_to_the_top(db_session, test_user, entity_ids):
    await upsert_entity_preference(
        test_user.id, entity_ids["NATO"], EntityRule.FOLLOW, db_session
    )
    await upsert_entity_preference(
        test_user.id, entity_ids["apple"], EntityRule.LESS, db_session
    )

    await upsert_entity_preference(
        test_user.id, entity_ids["NATO"], EntityRule.MUTE, db_session
    )

    preferences = await select_entity_preferences(test_user.id, db_session)
    assert [p.entity_name for p in preferences] == ["NATO", "apple"]


async def test_select_entity_preference_returns_the_rule(
    db_session, test_user, entity_ids
):
    await upsert_entity_preference(
        test_user.id, entity_ids["NATO"], EntityRule.LESS, db_session
    )

    preference = await select_entity_preference(
        test_user.id, entity_ids["NATO"], db_session
    )

    assert preference is not None
    assert preference.entity_id == entity_ids["NATO"]
    assert preference.entity_name == "NATO"
    assert preference.rule == EntityRule.LESS


async def test_select_entity_preference_is_none_without_a_rule(
    db_session, test_user, other_user_id, entity_ids
):
    await upsert_entity_preference(
        other_user_id, entity_ids["NATO"], EntityRule.MUTE, db_session
    )

    assert (
        await select_entity_preference(test_user.id, entity_ids["NATO"], db_session)
        is None
    )


async def test_listing_leaves_out_other_readers_rules(
    db_session, test_user, other_user_id, entity_ids
):
    await upsert_entity_preference(
        test_user.id, entity_ids["NATO"], EntityRule.FOLLOW, db_session
    )
    await upsert_entity_preference(
        other_user_id, entity_ids["Brexit"], EntityRule.MUTE, db_session
    )

    preferences = await select_entity_preferences(test_user.id, db_session)

    assert [p.entity_name for p in preferences] == ["NATO"]


async def test_delete_removes_only_that_rule(db_session, test_user, entity_ids):
    await upsert_entity_preference(
        test_user.id, entity_ids["NATO"], EntityRule.FOLLOW, db_session
    )
    await upsert_entity_preference(
        test_user.id, entity_ids["Brexit"], EntityRule.MUTE, db_session
    )

    deleted = await delete_entity_preference(
        test_user.id, entity_ids["NATO"], db_session
    )

    assert deleted is True
    preferences = await select_entity_preferences(test_user.id, db_session)
    assert [p.entity_name for p in preferences] == ["Brexit"]


async def test_delete_leaves_other_readers_rules_alone(
    db_session, test_user, other_user_id, entity_ids
):
    await upsert_entity_preference(
        test_user.id, entity_ids["NATO"], EntityRule.FOLLOW, db_session
    )
    await upsert_entity_preference(
        other_user_id, entity_ids["NATO"], EntityRule.MUTE, db_session
    )

    await delete_entity_preference(test_user.id, entity_ids["NATO"], db_session)

    [remaining] = await select_entity_preferences(other_user_id, db_session)
    assert remaining.rule == EntityRule.MUTE


async def test_delete_without_a_rule_returns_false(db_session, test_user, entity_ids):
    deleted = await delete_entity_preference(
        test_user.id, entity_ids["NATO"], db_session
    )

    assert deleted is False


async def test_select_muted_entity_ids_returns_only_muted_rules(db_session, test_user):
    ids = await get_or_create_entities(["Muted A", "Followed B", "Less C"], db_session)
    await upsert_entity_preference(
        test_user.id, ids["Muted A"], EntityRule.MUTE, db_session
    )
    await upsert_entity_preference(
        test_user.id, ids["Followed B"], EntityRule.FOLLOW, db_session
    )
    await upsert_entity_preference(
        test_user.id, ids["Less C"], EntityRule.LESS, db_session
    )

    assert await select_muted_entity_ids(test_user.id, db_session) == [ids["Muted A"]]


async def test_select_muted_entity_ids_is_empty_without_rules(db_session, test_user):
    assert await select_muted_entity_ids(test_user.id, db_session) == []
