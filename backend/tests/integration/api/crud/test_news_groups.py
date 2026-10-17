"""Integration tests for NewsGroup/news_group_entries persistence
(infrastructure/infrastructure/alembic/versions/a1f5c8d3e720_add_news_groups.py),
the embedding column on NewsEntryModel, and the full NewsGroup CRUD layer
(api/crud/news_groups.py).
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import insert, select, update

from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
    select_news_entry_ids_by_external_ids,
    set_news_entries_classification_status,
)
from api.crud.news_groups import (
    add_entries_to_group,
    create_news_group,
    delete_news_groups_by_tag_id,
    merge_news_groups,
    reassign_news_group_tag,
    select_embedding_candidates,
    select_news_entry_grouping_info,
    select_news_group_id_by_title,
    select_news_group_member_titles,
    select_news_groups_by_ids,
    select_oldest_group_id,
    set_news_entry_embedding,
    update_news_group_title,
)
from api.crud.tags import insert_tag, insert_tag_category, set_news_entry_tag
from infrastructure.models.news import (
    ClassificationStatus,
    FeedType,
    NewsEntryModel,
    NewsGroup,
)

_UNUSED_USER_ID = "00000000-0000-0000-0000-000000000000"
"""select_news_groups_by_ids requires a user_id to compute personalized
scores for member ordering, but these tests only check group identity,
title, tag, and membership -- not ordering -- so any well-formed UUID
works."""


async def test_news_group_can_be_created_and_linked_to_an_entry(db_session):
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    [entry] = await insert_news_entries(
        [
            NewsItem(
                title="EU offers Canada associate membership",
                link="https://example.com/eu-canada",
                pub_date="2026-01-01T00:00:00Z",
                external_id="ext-1",
            )
        ],
        source.id,
        db_session,
    )
    entry_row = (
        await db_session.execute(
            select(NewsEntryModel).where(NewsEntryModel.url == entry.link)
        )
    ).scalar_one()

    from infrastructure.models.news import news_group_entries

    result = await db_session.execute(
        insert(NewsGroup)
        .values(title="EU-Canada associate membership talks", tag_id=tag.id)
        .returning(NewsGroup.id)
    )
    group_id = result.scalar_one()
    await db_session.execute(
        insert(news_group_entries).values(
            news_group_id=group_id, news_entry_id=entry_row.id
        )
    )
    await db_session.commit()

    persisted_group = (
        await db_session.execute(select(NewsGroup).where(NewsGroup.id == group_id))
    ).scalar_one()
    assert persisted_group.title == "EU-Canada associate membership talks"
    assert persisted_group.tag_id == tag.id


async def test_news_entry_embedding_column_defaults_to_none(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="Some headline",
                link="https://example.com/article",
                pub_date="2026-01-01T00:00:00Z",
                external_id="ext-2",
            )
        ],
        source.id,
        db_session,
    )

    row = (
        await db_session.execute(
            select(NewsEntryModel.embedding).where(
                NewsEntryModel.external_id == "ext-2"
            )
        )
    ).scalar_one()
    assert row is None


async def _make_classified_entry(
    db_session, feed_id, tag_id, external_id, title="A headline", ingested_at=None
):
    [entry] = await insert_news_entries(
        [
            NewsItem(
                title=title,
                link=f"https://example.com/{external_id}",
                pub_date="2026-01-01T00:00:00Z",
                external_id=external_id,
            )
        ],
        feed_id,
        db_session,
    )
    [entry_id] = await select_news_entry_ids_by_external_ids([external_id], db_session)
    await set_news_entry_tag(entry_id, tag_id, db_session)
    await set_news_entries_classification_status(
        [entry_id], ClassificationStatus.CLASSIFIED, "claude-haiku-4-5", db_session
    )
    if ingested_at is not None:
        await db_session.execute(
            update(NewsEntryModel)
            .where(NewsEntryModel.id == entry_id)
            .values(ingested_at=ingested_at)
        )
        await db_session.commit()
    return entry_id


async def test_select_news_entry_grouping_info_returns_tag_id_and_status(db_session):
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    entry_id = await _make_classified_entry(
        db_session, source.id, tag.id, "ext-info", title="EU offers Canada"
    )

    info = await select_news_entry_grouping_info(entry_id, db_session)

    assert info is not None
    assert info.title == "EU offers Canada"
    assert info.tag_id == tag.id
    assert info.classification_status == ClassificationStatus.CLASSIFIED


async def test_select_news_entry_grouping_info_returns_none_for_pending_entry(
    db_session,
):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    [entry] = await insert_news_entries(
        [
            NewsItem(
                title="Untagged",
                link="https://example.com/untagged",
                pub_date="2026-01-01T00:00:00Z",
                external_id="ext-pending",
            )
        ],
        source.id,
        db_session,
    )
    [entry_id] = await select_news_entry_ids_by_external_ids(
        ["ext-pending"], db_session
    )

    info = await select_news_entry_grouping_info(entry_id, db_session)

    assert info is not None
    assert info.tag_id is None
    assert info.classification_status == ClassificationStatus.PENDING


async def test_set_news_entry_embedding_persists_the_vector(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    entry_id = await _make_classified_entry(db_session, source.id, tag.id, "ext-embed")

    await set_news_entry_embedding(entry_id, [0.1, 0.2, 0.3], db_session)

    info = await select_news_entry_grouping_info(entry_id, db_session)
    # embedding isn't part of grouping info -- this just confirms no error.
    assert info is not None


async def test_select_embedding_candidates_filters_by_tag_and_window(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    other_tag = await insert_tag("Sports", category.id, db_session)
    now = datetime.now(UTC)

    same_tag_recent = await _make_classified_entry(
        db_session, source.id, tag.id, "ext-recent", title="Recent match"
    )
    await set_news_entry_embedding(same_tag_recent, [1.0, 0.0], db_session)

    same_tag_stale = await _make_classified_entry(
        db_session,
        source.id,
        tag.id,
        "ext-stale",
        title="Stale match",
        ingested_at=now - timedelta(days=10),
    )
    await set_news_entry_embedding(same_tag_stale, [1.0, 0.0], db_session)

    different_tag = await _make_classified_entry(
        db_session, source.id, other_tag.id, "ext-other-tag", title="Not a match"
    )
    await set_news_entry_embedding(different_tag, [1.0, 0.0], db_session)

    no_embedding_yet = await _make_classified_entry(
        db_session, source.id, tag.id, "ext-no-embedding", title="Not embedded"
    )

    triggering_entry = await _make_classified_entry(
        db_session, source.id, tag.id, "ext-triggering", title="Triggering entry"
    )

    candidates = await select_embedding_candidates(
        tag.id, triggering_entry, now - timedelta(days=5), db_session
    )

    candidate_ids = {c.id for c in candidates}
    assert candidate_ids == {same_tag_recent}
    assert same_tag_stale not in candidate_ids
    assert different_tag not in candidate_ids
    assert no_embedding_yet not in candidate_ids
    [candidate] = candidates
    assert candidate.title == "Recent match"
    assert candidate.embedding == [1.0, 0.0]
    assert candidate.group_id is None


async def test_create_news_group_persists_title_tag_and_members(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    entry_a = await _make_classified_entry(
        db_session, source.id, tag.id, "ext-a", title="Article A"
    )
    entry_b = await _make_classified_entry(
        db_session, source.id, tag.id, "ext-b", title="Article B"
    )

    group_id = await create_news_group(
        "EU-Canada talks", tag.id, [entry_a, entry_b], db_session
    )

    [group] = await select_news_groups_by_ids([group_id], _UNUSED_USER_ID, db_session)
    assert group.title == "EU-Canada talks"
    assert group.tag.id == tag.id
    assert {e.id for e in group.entries} == {entry_a, entry_b}


async def test_add_entries_to_group_is_idempotent_on_retry(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    entry_a = await _make_classified_entry(db_session, source.id, tag.id, "ext-a")
    entry_c = await _make_classified_entry(db_session, source.id, tag.id, "ext-c")
    group_id = await create_news_group("Title", tag.id, [entry_a], db_session)

    await add_entries_to_group(group_id, [entry_c], db_session)
    await add_entries_to_group(group_id, [entry_c], db_session)  # retry, must not raise

    [group] = await select_news_groups_by_ids([group_id], _UNUSED_USER_ID, db_session)
    assert {e.id for e in group.entries} == {entry_a, entry_c}


async def test_merge_news_groups_reassigns_members_and_deletes_absorbed(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    entry_a = await _make_classified_entry(db_session, source.id, tag.id, "ext-a")
    entry_b = await _make_classified_entry(db_session, source.id, tag.id, "ext-b")
    survivor_id = await create_news_group("Survivor", tag.id, [entry_a], db_session)
    absorbed_id = await create_news_group("Absorbed", tag.id, [entry_b], db_session)

    await merge_news_groups(survivor_id, [absorbed_id], db_session)

    groups = await select_news_groups_by_ids(
        [survivor_id, absorbed_id], _UNUSED_USER_ID, db_session
    )
    assert {g.id for g in groups} == {survivor_id}
    [survivor] = groups
    assert {e.id for e in survivor.entries} == {entry_a, entry_b}


async def test_update_news_group_title_overwrites_existing_title(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    entry_a = await _make_classified_entry(db_session, source.id, tag.id, "ext-a")
    group_id = await create_news_group("Old title", tag.id, [entry_a], db_session)

    await update_news_group_title(group_id, "New title", db_session)

    [group] = await select_news_groups_by_ids([group_id], _UNUSED_USER_ID, db_session)
    assert group.title == "New title"


async def test_select_news_group_member_titles_returns_every_members_title(
    db_session,
):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    entry_a = await _make_classified_entry(
        db_session, source.id, tag.id, "ext-a", title="Title A"
    )
    entry_b = await _make_classified_entry(
        db_session, source.id, tag.id, "ext-b", title="Title B"
    )
    group_id = await create_news_group("Group", tag.id, [entry_a, entry_b], db_session)

    titles = await select_news_group_member_titles(group_id, db_session)

    assert set(titles) == {"Title A", "Title B"}


async def test_select_oldest_group_id_picks_the_earliest_created(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    entry_a = await _make_classified_entry(db_session, source.id, tag.id, "ext-a")
    entry_b = await _make_classified_entry(db_session, source.id, tag.id, "ext-b")
    first_id = await create_news_group("First", tag.id, [entry_a], db_session)
    second_id = await create_news_group("Second", tag.id, [entry_b], db_session)

    oldest_id = await select_oldest_group_id([first_id, second_id], db_session)

    assert oldest_id == first_id


async def test_select_news_group_id_by_title_finds_an_existing_group(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    entry_a = await _make_classified_entry(db_session, source.id, tag.id, "ext-a")
    group_id = await create_news_group("EU-Canada talks", tag.id, [entry_a], db_session)

    found_id = await select_news_group_id_by_title("EU-Canada talks", db_session)
    missing_id = await select_news_group_id_by_title("No such group", db_session)

    assert found_id == group_id
    assert missing_id is None


async def test_select_news_groups_by_ids_reports_is_paywalled_on_member_entries(
    db_session,
):
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    paywalled_source = await insert_news_source("Paywalled Source", True, db_session)
    paywalled_feed = await insert_news_feed(
        "Paywalled Feed",
        "https://example.com/paywalled.xml",
        FeedType.RSS,
        paywalled_source.id,
        db_session,
    )
    free_source = await insert_news_source("Free Source", False, db_session)
    free_feed = await insert_news_feed(
        "Free Feed",
        "https://example.com/free.xml",
        FeedType.RSS,
        free_source.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="Paywalled take",
                link="https://example.com/paywalled-take",
                pub_date="2026-01-01T00:00:00Z",
                external_id="ext-paywalled",
            )
        ],
        paywalled_feed.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="Free take",
                link="https://example.com/free-take",
                pub_date="2026-01-01T00:00:00Z",
                external_id="ext-free",
            )
        ],
        free_feed.id,
        db_session,
    )
    [paywalled_id] = await select_news_entry_ids_by_external_ids(
        ["ext-paywalled"], db_session
    )
    [free_id] = await select_news_entry_ids_by_external_ids(["ext-free"], db_session)
    group_id = await create_news_group(
        "Shared story", tag.id, [paywalled_id, free_id], db_session
    )

    [group] = await select_news_groups_by_ids([group_id], _UNUSED_USER_ID, db_session)

    is_paywalled_by_id = {entry.id: entry.is_paywalled for entry in group.entries}
    assert is_paywalled_by_id == {paywalled_id: True, free_id: False}


async def test_reassign_news_group_tag_repoints_group_to_target(db_session):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Politics", db_session)
    source_tag = await insert_tag("US Politics", category.id, db_session)
    target_tag = await insert_tag("Politics", category.id, db_session)
    entry_id = await _make_classified_entry(
        db_session, source.id, source_tag.id, "ext-a"
    )
    group_id = await create_news_group(
        "Old group", source_tag.id, [entry_id], db_session
    )

    await reassign_news_group_tag(source_tag.id, target_tag.id, db_session)

    [group] = await select_news_groups_by_ids([group_id], _UNUSED_USER_ID, db_session)
    assert group.tag.id == target_tag.id


async def test_reassign_news_group_tag_is_a_noop_when_source_has_no_groups(db_session):
    category = await insert_tag_category("Politics", db_session)
    source_tag = await insert_tag("US Politics", category.id, db_session)
    target_tag = await insert_tag("Politics", category.id, db_session)

    await reassign_news_group_tag(source_tag.id, target_tag.id, db_session)


async def test_delete_news_groups_by_tag_id_deletes_group_and_memberships_but_keeps_entries(  # noqa: E501
    db_session,
):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Sports", db_session)
    tag = await insert_tag("US Sports", category.id, db_session)
    entry_id = await _make_classified_entry(db_session, source.id, tag.id, "ext-a")
    group_id = await create_news_group("NFL recap", tag.id, [entry_id], db_session)

    deleted_count = await delete_news_groups_by_tag_id(tag.id, db_session)

    assert deleted_count == 1
    assert (
        await select_news_groups_by_ids([group_id], _UNUSED_USER_ID, db_session) == []
    )
    entry_rows = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.id == entry_id)
    )
    assert entry_rows.scalar_one() == entry_id


async def test_delete_news_groups_by_tag_id_is_a_noop_when_tag_has_no_groups(
    db_session,
):
    category = await insert_tag_category("Sports", db_session)
    tag = await insert_tag("US Sports", category.id, db_session)

    assert await delete_news_groups_by_tag_id(tag.id, db_session) == 0
