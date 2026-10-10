"""Integration tests for the KER-145 tag-consolidation migration's business
logic (api/services/tag_merging.py) -- merging several overly-granular Tag
rows into one broader tag per group, and removing a tag entirely with no
replacement.

Run against real Postgres (see tests/integration/conftest.py) since the
merge logic's correctness hinges on real composite-PK conflict handling in
`news_entry_tags`/`selected_tags` and real FK-constrained deletes, not
something a mock could stand in for.
"""

from fastapi_users.password import PasswordHelper

from api.crud.tags import (
    insert_tag,
    insert_tag_category,
    select_tag_category_by_name,
    select_tags_by_titles,
)
from api.crud.users import replace_user_tag_preferences, select_tag_preferences_for_tags
from api.services.tag_merging import (
    MergeGroup,
    _ensure_target_category_id,
    _ensure_target_tag_id,
    _merge_tag_preferences,
)
from infrastructure.models.user import TagPreference, User


async def test_ensure_target_category_id_creates_category_when_missing(db_session):
    group = MergeGroup(
        name="Politics",
        source_titles=["US Politics", "UK Politics", "Europe Politics"],
        target_title="Politics",
        target_category_name="Politics",
    )

    category_id = await _ensure_target_category_id(group, db_session)

    category = await select_tag_category_by_name("Politics", db_session)
    assert category is not None
    assert category.id == category_id


async def test_ensure_target_category_id_reuses_existing_target_category(db_session):
    existing = await insert_tag_category("Politics", db_session)
    group = MergeGroup(
        name="Politics",
        source_titles=["US Politics", "UK Politics", "Europe Politics"],
        target_title="Politics",
        target_category_name="Politics",
    )

    category_id = await _ensure_target_category_id(group, db_session)

    assert category_id == existing.id


async def test_ensure_target_category_id_renames_old_category_when_present(db_session):
    world = await insert_tag_category("World", db_session)
    group = MergeGroup(
        name="International Affairs",
        source_titles=["Middle East", "Ukraine Russia"],
        target_title="International Affairs",
        target_category_name="International Affairs",
        rename_category_from="World",
    )

    category_id = await _ensure_target_category_id(group, db_session)

    assert category_id == world.id
    assert await select_tag_category_by_name("World", db_session) is None
    renamed = await select_tag_category_by_name("International Affairs", db_session)
    assert renamed is not None
    assert renamed.id == world.id


async def test_ensure_target_category_id_is_idempotent_after_rename(db_session):
    world = await insert_tag_category("World", db_session)
    group = MergeGroup(
        name="International Affairs",
        source_titles=["Middle East"],
        target_title="International Affairs",
        target_category_name="International Affairs",
        rename_category_from="World",
    )
    first_id = await _ensure_target_category_id(group, db_session)

    second_id = await _ensure_target_category_id(group, db_session)

    assert second_id == first_id == world.id


async def test_ensure_target_tag_id_creates_tag_when_missing(db_session):
    category = await insert_tag_category("Politics", db_session)

    tag_id = await _ensure_target_tag_id("Politics", category.id, db_session)

    found = await select_tags_by_titles(["Politics"], db_session)
    assert [tag.id for tag in found] == [tag_id]


async def test_ensure_target_tag_id_reuses_existing_tag(db_session):
    category = await insert_tag_category("Politics", db_session)
    existing = await insert_tag("Politics", category.id, db_session)

    tag_id = await _ensure_target_tag_id("Politics", category.id, db_session)

    assert tag_id == existing.id


async def test_merge_tag_preferences_carries_over_single_non_normal_value(
    db_session, test_user
):
    category = await insert_tag_category("Politics", db_session)
    us_politics = await insert_tag("US Politics", category.id, db_session)
    uk_politics = await insert_tag("UK Politics", category.id, db_session)
    target = await insert_tag("Politics", category.id, db_session)
    await replace_user_tag_preferences(
        test_user.id, {us_politics.id: TagPreference.MUTED}, db_session
    )

    await _merge_tag_preferences(
        [us_politics.id, uk_politics.id], target.id, "Politics", db_session
    )

    rows = await select_tag_preferences_for_tags([target.id], db_session)
    assert rows == [(test_user.id, target.id, TagPreference.MUTED)]


async def test_merge_tag_preferences_leaves_no_row_when_every_source_is_normal(
    db_session, test_user
):
    category = await insert_tag_category("Politics", db_session)
    us_politics = await insert_tag("US Politics", category.id, db_session)
    target = await insert_tag("Politics", category.id, db_session)
    # test_user has no selected_tags row at all for us_politics -- "normal"
    # is the absence of a row, per TagPreference's docstring.

    await _merge_tag_preferences([us_politics.id], target.id, "Politics", db_session)

    assert await select_tag_preferences_for_tags([target.id], db_session) == []


async def test_merge_tag_preferences_logs_and_skips_on_muted_and_priority_conflict(
    db_session, test_user, caplog
):
    category = await insert_tag_category("Politics", db_session)
    us_politics = await insert_tag("US Politics", category.id, db_session)
    uk_politics = await insert_tag("UK Politics", category.id, db_session)
    target = await insert_tag("Politics", category.id, db_session)
    await replace_user_tag_preferences(
        test_user.id,
        {us_politics.id: TagPreference.MUTED, uk_politics.id: TagPreference.PRIORITY},
        db_session,
    )

    await _merge_tag_preferences(
        [us_politics.id, uk_politics.id], target.id, "Politics", db_session
    )

    assert await select_tag_preferences_for_tags([target.id], db_session) == []
    assert str(test_user.id) in caplog.text
    assert "Politics" in caplog.text


async def test_merge_tag_preferences_resolves_each_user_independently(
    db_session, test_user
):
    other_user = User(
        email="second@example.com",
        hashed_password=PasswordHelper().hash("s3cr3t-password"),
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(other_user)
    await db_session.commit()
    await db_session.refresh(other_user)

    category = await insert_tag_category("Politics", db_session)
    us_politics = await insert_tag("US Politics", category.id, db_session)
    uk_politics = await insert_tag("UK Politics", category.id, db_session)
    target = await insert_tag("Politics", category.id, db_session)
    await replace_user_tag_preferences(
        test_user.id, {us_politics.id: TagPreference.PRIORITY}, db_session
    )
    await replace_user_tag_preferences(
        other_user.id, {uk_politics.id: TagPreference.MUTED}, db_session
    )

    await _merge_tag_preferences(
        [us_politics.id, uk_politics.id], target.id, "Politics", db_session
    )

    rows = await select_tag_preferences_for_tags([target.id], db_session)
    assert set(rows) == {
        (test_user.id, target.id, TagPreference.PRIORITY),
        (other_user.id, target.id, TagPreference.MUTED),
    }


async def test_merge_tag_preferences_deletes_every_source_row(db_session, test_user):
    category = await insert_tag_category("Politics", db_session)
    us_politics = await insert_tag("US Politics", category.id, db_session)
    uk_politics = await insert_tag("UK Politics", category.id, db_session)
    target = await insert_tag("Politics", category.id, db_session)
    await replace_user_tag_preferences(
        test_user.id, {us_politics.id: TagPreference.MUTED}, db_session
    )

    await _merge_tag_preferences(
        [us_politics.id, uk_politics.id], target.id, "Politics", db_session
    )

    assert (
        await select_tag_preferences_for_tags(
            [us_politics.id, uk_politics.id], db_session
        )
        == []
    )
