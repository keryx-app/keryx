"""Integration tests for the KER-145 tag-consolidation migration's business
logic (api/services/tag_merging.py) -- merging several overly-granular Tag
rows into one broader tag per group, and removing a tag entirely with no
replacement.

Run against real Postgres (see tests/integration/conftest.py) since the
merge logic's correctness hinges on real composite-PK conflict handling in
`news_entry_tags`/`selected_tags` and real FK-constrained deletes, not
something a mock could stand in for.
"""

from datetime import UTC, datetime

from fastapi_users.password import PasswordHelper
from sqlalchemy import select

from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
    select_news_entry_ids_by_external_ids,
    set_news_entries_classification_status,
)
from api.crud.news_groups import create_news_group, select_news_groups_by_ids
from api.crud.stories import sync_story_update_with_group
from api.crud.summaries import insert_summary, insert_summary_topics
from api.crud.tags import (
    insert_tag,
    insert_tag_category,
    select_tag_category_by_name,
    select_tags_by_titles,
    set_news_entry_tag,
)
from api.crud.users import replace_user_tag_preferences, select_tag_preferences_for_tags
from api.services.tag_merging import (
    MergeGroup,
    _ensure_target_category_id,
    _ensure_target_tag_id,
    _merge_tag_preferences,
    merge_tag_group,
    remove_tag_entirely,
)
from infrastructure.models.news import (
    ClassificationStatus,
    FeedType,
    NewsEntryModel,
    Story,
    StoryUpdate,
)
from infrastructure.models.summary import SummaryTopic
from infrastructure.models.user import TagPreference, User

_UNUSED_USER_ID = "00000000-0000-0000-0000-000000000000"
"""select_news_groups_by_ids requires a user_id to compute personalized
scores for member ordering, but these tests only check group identity and
tag -- not ordering -- so any well-formed UUID works (same convention as
tests/integration/api/crud/test_news_groups.py)."""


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


async def test_merge_tag_group_repoints_entries_groups_and_preferences_then_deletes_sources(  # noqa: E501
    db_session, test_user
):
    news_source = await insert_news_source("Test Source", False, db_session)
    feed = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Politics", db_session)
    us_politics = await insert_tag("US Politics", category.id, db_session)
    uk_politics = await insert_tag("UK Politics", category.id, db_session)
    europe_politics = await insert_tag("Europe Politics", category.id, db_session)
    await insert_tag("Immigration And Borders", category.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date="2026-01-01T00:00:00Z",
                external_id="ext-a",
            )
        ],
        feed.id,
        db_session,
    )
    [entry_id] = await select_news_entry_ids_by_external_ids(["ext-a"], db_session)
    await set_news_entry_tag(entry_id, us_politics.id, db_session)
    await set_news_entries_classification_status(
        [entry_id], ClassificationStatus.CLASSIFIED, "claude-haiku-4-5", db_session
    )
    group_id = await create_news_group(
        "Election fallout", uk_politics.id, [entry_id], db_session
    )
    await sync_story_update_with_group(group_id, db_session)
    await replace_user_tag_preferences(
        test_user.id, {europe_politics.id: TagPreference.PRIORITY}, db_session
    )
    group = MergeGroup(
        name="Politics",
        source_titles=["US Politics", "UK Politics", "Europe Politics"],
        target_title="Politics",
        target_category_name="Politics",
    )

    await merge_tag_group(group, db_session)

    [target] = await select_tags_by_titles(["Politics"], db_session)
    assert (
        await select_tags_by_titles(
            ["US Politics", "UK Politics", "Europe Politics"], db_session
        )
        == []
    )
    [persisted_group] = await select_news_groups_by_ids(
        [group_id], _UNUSED_USER_ID, db_session
    )
    assert persisted_group.tag.id == target.id
    story_tag_ids = await db_session.execute(
        select(Story.tag_id, StoryUpdate.tag_id).join(
            StoryUpdate, StoryUpdate.story_id == Story.id
        )
    )
    assert story_tag_ids.all() == [(target.id, target.id)]
    prefs = await select_tag_preferences_for_tags([target.id], db_session)
    assert prefs == [(test_user.id, target.id, TagPreference.PRIORITY)]
    # "Immigration And Borders" is untouched -- it isn't part of this group.
    assert (
        len(await select_tags_by_titles(["Immigration And Borders"], db_session)) == 1
    )


async def test_merge_tag_group_is_idempotent(db_session):
    category = await insert_tag_category("Politics", db_session)
    await insert_tag("US Politics", category.id, db_session)
    group = MergeGroup(
        name="Politics",
        source_titles=["US Politics", "UK Politics", "Europe Politics"],
        target_title="Politics",
        target_category_name="Politics",
    )
    await merge_tag_group(group, db_session)

    await merge_tag_group(group, db_session)

    assert len(await select_tags_by_titles(["Politics"], db_session)) == 1


async def test_merge_tag_group_renames_world_category_for_international_affairs(
    db_session,
):
    world = await insert_tag_category("World", db_session)
    await insert_tag("Middle East", world.id, db_session)
    group = MergeGroup(
        name="International Affairs",
        source_titles=[
            "Middle East",
            "Ukraine Russia",
            "Asia Pacific",
            "Africa",
            "Latin America",
        ],
        target_title="International Affairs",
        target_category_name="International Affairs",
        rename_category_from="World",
    )

    await merge_tag_group(group, db_session)

    assert await select_tag_category_by_name("World", db_session) is None
    renamed = await select_tag_category_by_name("International Affairs", db_session)
    assert renamed is not None
    [target] = await select_tags_by_titles(["International Affairs"], db_session)
    assert target.category_id == renamed.id


async def test_remove_tag_entirely_untags_entries_marks_uncategorized_and_cleans_up(
    db_session, test_user
):
    news_source = await insert_news_source("Test Source", False, db_session)
    feed = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Sports", db_session)
    tag = await insert_tag("US Sports", category.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date="2026-01-01T00:00:00Z",
                external_id="ext-a",
            )
        ],
        feed.id,
        db_session,
    )
    [entry_id] = await select_news_entry_ids_by_external_ids(["ext-a"], db_session)
    await set_news_entry_tag(entry_id, tag.id, db_session)
    await set_news_entries_classification_status(
        [entry_id], ClassificationStatus.CLASSIFIED, "claude-haiku-4-5", db_session
    )
    group_id = await create_news_group("NFL recap", tag.id, [entry_id], db_session)
    await sync_story_update_with_group(group_id, db_session)
    await replace_user_tag_preferences(
        test_user.id, {tag.id: TagPreference.MUTED}, db_session
    )

    await remove_tag_entirely("US Sports", db_session)

    assert await select_tags_by_titles(["US Sports"], db_session) == []
    assert (
        await select_news_groups_by_ids([group_id], _UNUSED_USER_ID, db_session) == []
    )
    assert await select_tag_preferences_for_tags([tag.id], db_session) == []
    entry_row = await db_session.execute(
        select(NewsEntryModel.classification_status).where(
            NewsEntryModel.id == entry_id
        )
    )
    assert entry_row.scalar_one() == ClassificationStatus.UNCATEGORIZED
    assert (await db_session.execute(select(Story.id))).all() == []


async def test_remove_tag_entirely_is_idempotent_when_already_removed(db_session):
    await remove_tag_entirely("US Sports", db_session)


async def test_merge_tag_group_reassigns_summary_topics_to_target(
    db_session, test_user
):
    category = await insert_tag_category("Politics", db_session)
    us_politics = await insert_tag("US Politics", category.id, db_session)
    await insert_tag("UK Politics", category.id, db_session)
    await insert_tag("Europe Politics", category.id, db_session)
    summary = await insert_summary(
        test_user.id,
        datetime(2026, 1, 1, tzinfo=UTC),
        datetime(2026, 1, 2, tzinfo=UTC),
        db_session,
    )
    await insert_summary_topics(
        summary.id,
        [
            {
                "position": 0,
                "tag_id": us_politics.id,
                "text": "Some paragraph",
                "entry_ids": [],
            }
        ],
        db_session,
    )
    group = MergeGroup(
        name="Politics",
        source_titles=["US Politics", "UK Politics", "Europe Politics"],
        target_title="Politics",
        target_category_name="Politics",
    )

    await merge_tag_group(group, db_session)

    [target] = await select_tags_by_titles(["Politics"], db_session)
    result = await db_session.execute(
        select(SummaryTopic.tag_id).where(SummaryTopic.summary_id == summary.id)
    )
    assert result.scalar_one() == target.id


async def test_ensure_target_category_id_skips_rename_and_warns_when_target_already_exists_too(  # noqa: E501
    db_session, caplog
):
    world = await insert_tag_category("World", db_session)
    existing_target = await insert_tag_category("International Affairs", db_session)
    group = MergeGroup(
        name="International Affairs",
        source_titles=["Middle East"],
        target_title="International Affairs",
        target_category_name="International Affairs",
        rename_category_from="World",
    )

    category_id = await _ensure_target_category_id(group, db_session)

    assert category_id == existing_target.id
    # "World" is untouched -- not renamed, not deleted -- since the rename
    # would have collided with the already-existing target category name.
    still_there = await select_tag_category_by_name("World", db_session)
    assert still_there is not None
    assert still_there.id == world.id
    assert "World" in caplog.text
    assert "International Affairs" in caplog.text


async def test_remove_tag_entirely_deletes_summary_topics(db_session, test_user):
    category = await insert_tag_category("Sports", db_session)
    tag = await insert_tag("US Sports", category.id, db_session)
    summary = await insert_summary(
        test_user.id,
        datetime(2026, 1, 1, tzinfo=UTC),
        datetime(2026, 1, 2, tzinfo=UTC),
        db_session,
    )
    await insert_summary_topics(
        summary.id,
        [{"position": 0, "tag_id": tag.id, "text": "Some paragraph", "entry_ids": []}],
        db_session,
    )

    await remove_tag_entirely("US Sports", db_session)

    remaining = await db_session.execute(
        select(SummaryTopic).where(SummaryTopic.summary_id == summary.id)
    )
    assert remaining.first() is None
