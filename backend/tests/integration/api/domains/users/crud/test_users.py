"""Integration tests for `select_user_tag_preferences`, `select_muted_tag_ids`,
and `replace_user_tag_preferences` (api/domains/users/crud/users.py).

Run against real Postgres (see tests/integration/conftest.py and
tests/integration/api/conftest.py for the persisted `test_user` fixture) so
the delete-then-insert replace and the "normal is absence of a row" invariant
are exercised against the real `selected_tags` table.
"""

from datetime import UTC, datetime, timedelta

from fastapi_users.password import PasswordHelper
from sqlalchemy import select

from api.domains.taxonomy.crud.tags import select_tag_category_by_name
from api.domains.taxonomy.service.tags import register_tag, register_tag_category
from api.domains.users.crud.users import (
    delete_tag_preferences_for_tags,
    replace_user_tag_preferences,
    select_active_user_ids,
    select_all_user_ids,
    select_muted_tag_ids,
    select_tag_preferences_for_tags,
    select_user_tag_preferences,
    set_user_onboarding_completed,
    update_user_last_seen_at,
    upsert_tag_preference,
)
from infrastructure.models.user import AccessToken, TagPreference, User, selected_tags


async def create_tag(db_session, title="Football", category_name="Sports"):
    category = await select_tag_category_by_name(category_name, db_session)
    if category is None:
        category = await register_tag_category(category_name, db_session)
    return await register_tag(title, category.id, db_session)


async def fetch_rows(db_session, user_id) -> dict[str, str]:
    result = await db_session.execute(
        select(selected_tags.c.tag_id, selected_tags.c.preference).where(
            selected_tags.c.user_id == user_id
        )
    )
    return {row.tag_id: row.preference for row in result}


async def test_select_user_tag_preferences_returns_empty_when_nothing_stored(
    db_session, test_user
):
    assert await select_user_tag_preferences(test_user.id, db_session) == {}


async def test_replace_stores_only_non_normal_rows(db_session, test_user):
    football = await create_tag(db_session)
    cricket = await create_tag(db_session, title="Cricket", category_name="Sports")
    ai = await create_tag(db_session, title="AI", category_name="Technology")

    await replace_user_tag_preferences(
        test_user.id,
        {
            football.id: TagPreference.MUTED,
            cricket.id: TagPreference.PRIORITY,
            ai.id: TagPreference.NORMAL,
        },
        db_session,
    )

    assert await fetch_rows(db_session, test_user.id) == {
        football.id: "muted",
        cricket.id: "priority",
    }


async def test_select_user_tag_preferences_maps_tag_id_to_enum(db_session, test_user):
    football = await create_tag(db_session)
    await replace_user_tag_preferences(
        test_user.id, {football.id: TagPreference.PRIORITY}, db_session
    )

    prefs = await select_user_tag_preferences(test_user.id, db_session)

    assert prefs == {football.id: TagPreference.PRIORITY}
    assert isinstance(prefs[football.id], TagPreference)


async def test_replace_is_a_full_replace(db_session, test_user):
    football = await create_tag(db_session)
    cricket = await create_tag(db_session, title="Cricket", category_name="Sports")
    await replace_user_tag_preferences(
        test_user.id, {football.id: TagPreference.MUTED}, db_session
    )

    await replace_user_tag_preferences(
        test_user.id, {cricket.id: TagPreference.PRIORITY}, db_session
    )

    assert await fetch_rows(db_session, test_user.id) == {cricket.id: "priority"}


async def test_replace_with_all_normal_clears_every_row(db_session, test_user):
    football = await create_tag(db_session)
    await replace_user_tag_preferences(
        test_user.id, {football.id: TagPreference.MUTED}, db_session
    )

    await replace_user_tag_preferences(
        test_user.id, {football.id: TagPreference.NORMAL}, db_session
    )

    assert await fetch_rows(db_session, test_user.id) == {}


async def test_select_muted_tag_ids_returns_only_muted(db_session, test_user):
    football = await create_tag(db_session)
    cricket = await create_tag(db_session, title="Cricket", category_name="Sports")
    ai = await create_tag(db_session, title="AI", category_name="Technology")
    await replace_user_tag_preferences(
        test_user.id,
        {
            football.id: TagPreference.MUTED,
            cricket.id: TagPreference.MUTED,
            ai.id: TagPreference.PRIORITY,
        },
        db_session,
    )

    muted = await select_muted_tag_ids(test_user.id, db_session)

    assert set(muted) == {football.id, cricket.id}


async def test_select_muted_tag_ids_is_empty_when_none_muted(db_session, test_user):
    football = await create_tag(db_session)
    await replace_user_tag_preferences(
        test_user.id, {football.id: TagPreference.PRIORITY}, db_session
    )

    assert await select_muted_tag_ids(test_user.id, db_session) == []


async def test_set_user_onboarding_completed_flips_the_flag(db_session, test_user):
    assert test_user.has_completed_onboarding is False

    await set_user_onboarding_completed(test_user.id, db_session)

    await db_session.refresh(test_user)
    assert test_user.has_completed_onboarding is True


async def test_set_user_onboarding_completed_is_idempotent(db_session, test_user):
    await set_user_onboarding_completed(test_user.id, db_session)
    await set_user_onboarding_completed(test_user.id, db_session)

    await db_session.refresh(test_user)
    assert test_user.has_completed_onboarding is True


async def test_replace_sets_preferences_updated_at(db_session, test_user):
    assert test_user.preferences_updated_at is None
    football = await create_tag(db_session)

    await replace_user_tag_preferences(
        test_user.id, {football.id: TagPreference.MUTED}, db_session
    )

    await db_session.refresh(test_user)
    assert test_user.preferences_updated_at is not None
    # Loose "close to now" bound rather than a tight before/after window --
    # the column is set via the Postgres-side func.now(), not the app
    # process's clock, and the two can differ by a few milliseconds even
    # when nothing is actually wrong.
    drift = abs((datetime.now(UTC) - test_user.preferences_updated_at).total_seconds())
    assert drift < 5


async def test_replace_advances_preferences_updated_at_on_each_call(
    db_session, test_user
):
    football = await create_tag(db_session)
    await replace_user_tag_preferences(
        test_user.id, {football.id: TagPreference.MUTED}, db_session
    )
    await db_session.refresh(test_user)
    first_timestamp = test_user.preferences_updated_at

    await replace_user_tag_preferences(
        test_user.id, {football.id: TagPreference.PRIORITY}, db_session
    )
    await db_session.refresh(test_user)

    assert test_user.preferences_updated_at >= first_timestamp


async def test_select_all_user_ids_returns_every_persisted_user(db_session, test_user):
    other = User(
        email="second@example.com",
        hashed_password=PasswordHelper().hash("s3cr3t-password"),
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(other)
    await db_session.commit()
    await db_session.refresh(other)

    user_ids = await select_all_user_ids(db_session)

    assert set(user_ids) == {test_user.id, other.id}


async def test_select_tag_preferences_for_tags_returns_rows_for_matching_tags(
    db_session, test_user
):
    football = await create_tag(db_session)
    cricket = await create_tag(db_session, title="Cricket", category_name="Sports")
    ai = await create_tag(db_session, title="AI", category_name="Technology")
    await replace_user_tag_preferences(
        test_user.id,
        {
            football.id: TagPreference.MUTED,
            cricket.id: TagPreference.PRIORITY,
            ai.id: TagPreference.PRIORITY,
        },
        db_session,
    )

    rows = await select_tag_preferences_for_tags([football.id, cricket.id], db_session)

    assert set(rows) == {
        (test_user.id, football.id, TagPreference.MUTED),
        (test_user.id, cricket.id, TagPreference.PRIORITY),
    }


async def test_select_tag_preferences_for_tags_returns_empty_for_no_matches(
    db_session, test_user
):
    assert await select_tag_preferences_for_tags(["does-not-exist"], db_session) == []


async def test_upsert_tag_preference_inserts_a_new_row(db_session, test_user):
    football = await create_tag(db_session)

    await upsert_tag_preference(
        test_user.id, football.id, TagPreference.PRIORITY, db_session
    )

    assert await fetch_rows(db_session, test_user.id) == {football.id: "priority"}


async def test_upsert_tag_preference_overwrites_an_existing_row(db_session, test_user):
    football = await create_tag(db_session)
    await upsert_tag_preference(
        test_user.id, football.id, TagPreference.MUTED, db_session
    )

    await upsert_tag_preference(
        test_user.id, football.id, TagPreference.PRIORITY, db_session
    )

    assert await fetch_rows(db_session, test_user.id) == {football.id: "priority"}


async def test_delete_tag_preferences_for_tags_removes_only_matching_rows(
    db_session, test_user
):
    football = await create_tag(db_session)
    cricket = await create_tag(db_session, title="Cricket", category_name="Sports")
    await replace_user_tag_preferences(
        test_user.id,
        {football.id: TagPreference.MUTED, cricket.id: TagPreference.PRIORITY},
        db_session,
    )

    await delete_tag_preferences_for_tags([football.id], db_session)

    assert await fetch_rows(db_session, test_user.id) == {cricket.id: "priority"}


async def test_delete_tag_preferences_for_tags_is_a_noop_on_empty_list(
    db_session, test_user
):
    football = await create_tag(db_session)
    await replace_user_tag_preferences(
        test_user.id, {football.id: TagPreference.MUTED}, db_session
    )

    await delete_tag_preferences_for_tags([], db_session)

    assert await fetch_rows(db_session, test_user.id) == {football.id: "muted"}


async def test_select_active_user_ids_returns_users_with_a_recent_login(
    db_session, test_user
):
    now = datetime.now(UTC)
    dormant = User(
        email="dormant@example.com",
        hashed_password=PasswordHelper().hash("s3cr3t-password"),
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    never_logged_in = User(
        email="never@example.com",
        hashed_password=PasswordHelper().hash("s3cr3t-password"),
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add_all([dormant, never_logged_in])
    await db_session.commit()
    db_session.add_all(
        [
            AccessToken(
                token="recent-token-1",
                user_id=test_user.id,
                created_at=now - timedelta(days=1),
            ),
            AccessToken(
                token="recent-token-2",
                user_id=test_user.id,
                created_at=now - timedelta(days=3),
            ),
            AccessToken(
                token="old-token",
                user_id=dormant.id,
                created_at=now - timedelta(days=20),
            ),
        ]
    )
    await db_session.commit()

    user_ids = await select_active_user_ids(now - timedelta(days=14), db_session)

    assert user_ids == [test_user.id]


async def test_update_last_seen_returns_the_previous_value_and_stores_the_new_one(
    db_session, test_user
):
    first = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
    second = first + timedelta(days=2)

    assert await update_user_last_seen_at(test_user.id, first, db_session) is None
    assert await update_user_last_seen_at(test_user.id, second, db_session) == first

    stored = await db_session.scalar(
        select(User.last_seen_at)
        .where(User.id == test_user.id)
        .execution_options(populate_existing=True)
    )
    assert stored == second
