"""Integration tests for the summary topic-candidate queries
(api/crud/summaries.py). Runs against the real test Postgres database (see
tests/integration/conftest.py).
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select

from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
)
from api.crud.news_groups import add_entries_to_group, create_news_group
from api.crud.summaries import (
    count_new_candidate_groups,
    count_new_candidate_standalone_entries,
    count_summaries_since,
    delete_summary_topics_by_tag_id,
    insert_summary,
    insert_summary_topics,
    reassign_summary_topic_tag,
    select_group_candidates,
    select_latest_summary,
    select_pending_summary,
    select_standalone_entry_candidates,
    select_summary_status,
    select_summary_topics_with_sources,
    select_summary_window,
)
from api.crud.tags import insert_tag, insert_tag_category, set_news_entry_tag
from infrastructure.models.news import FeedType, NewsEntryModel
from infrastructure.models.summary import (
    Summary,
    SummaryKind,
    SummaryStatus,
    SummaryTopic,
    summary_topic_entries,
)
from infrastructure.models.user import User

_NOW = datetime(2026, 9, 20, 12, 0, tzinfo=UTC)
_WINDOW_START = _NOW - timedelta(hours=12)


@pytest.fixture
async def user_id(db_session):
    user = User(
        email=f"summary-owner-{uuid.uuid4()}@example.com",
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    created_user_id = user.id
    yield created_user_id
    await db_session.execute(delete(Summary).where(Summary.user_id == created_user_id))
    await db_session.execute(delete(User).where(User.id == created_user_id))
    await db_session.commit()


async def make_tag(db_session, title="Formula 1", category_name="Motorsport") -> str:
    category = await insert_tag_category(category_name, db_session)
    tag = await insert_tag(title, category.id, db_session)
    return tag.id


async def make_entry(db_session, external_id: str, pub_date: datetime) -> str:
    # Named after external_id (always unique per call within a test) since a
    # test may call make_entry more than once, and news_sources.name is unique.
    news_source = await insert_news_source(
        f"Test Source {external_id}", False, db_session
    )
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
                title=f"Story {external_id}",
                link=f"https://example.com/{external_id}",
                pub_date=pub_date,
                external_id=external_id,
            )
        ],
        source.id,
        db_session,
    )
    result = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.external_id == external_id)
    )
    return result.scalar_one()


async def test_select_group_candidates_counts_only_in_window_members(db_session):
    tag_id = await make_tag(db_session)
    in_window_entry = await make_entry(
        db_session, "group-in-window", _NOW - timedelta(hours=1)
    )
    out_of_window_entry = await make_entry(
        db_session, "group-out-of-window", _NOW - timedelta(days=10)
    )
    group_id = await create_news_group(
        "Norris takes pole", tag_id, [in_window_entry], db_session
    )
    await add_entries_to_group(group_id, [out_of_window_entry], db_session)

    [candidate] = await select_group_candidates([], _WINDOW_START, _NOW, db_session)

    assert candidate.item_key == group_id
    assert candidate.tag_id == tag_id
    assert candidate.source_count == 1
    assert candidate.entry_ids == [in_window_entry]


async def test_select_group_candidates_excludes_muted_tags(db_session):
    tag_id = await make_tag(db_session)
    entry_id = await make_entry(db_session, "muted-group", _NOW - timedelta(hours=1))
    await create_news_group("Some story", tag_id, [entry_id], db_session)

    candidates = await select_group_candidates(
        [tag_id], _WINDOW_START, _NOW, db_session
    )

    assert candidates == []


async def test_select_group_candidates_excludes_groups_with_no_in_window_members(
    db_session,
):
    tag_id = await make_tag(db_session)
    entry_id = await make_entry(db_session, "old-group", _NOW - timedelta(days=10))
    await create_news_group("Old story", tag_id, [entry_id], db_session)

    candidates = await select_group_candidates([], _WINDOW_START, _NOW, db_session)

    assert candidates == []


async def test_select_standalone_entry_candidates_returns_tagged_ungrouped_entries(
    db_session,
):
    tag_id = await make_tag(db_session)
    entry_id = await make_entry(db_session, "standalone-1", _NOW - timedelta(hours=1))
    await set_news_entry_tag(entry_id, tag_id, db_session)

    [candidate] = await select_standalone_entry_candidates(
        [], _WINDOW_START, _NOW, db_session
    )

    assert candidate.item_key == entry_id
    assert candidate.tag_id == tag_id
    assert candidate.source_count == 1
    assert candidate.entry_ids == [entry_id]


async def test_select_standalone_entry_candidates_excludes_grouped_entries(db_session):
    tag_id = await make_tag(db_session)
    entry_id = await make_entry(db_session, "grouped-entry", _NOW - timedelta(hours=1))
    await set_news_entry_tag(entry_id, tag_id, db_session)
    await create_news_group("A story", tag_id, [entry_id], db_session)

    candidates = await select_standalone_entry_candidates(
        [], _WINDOW_START, _NOW, db_session
    )

    assert candidates == []


async def test_select_standalone_entry_candidates_excludes_untagged_entries(db_session):
    await make_entry(db_session, "untagged", _NOW - timedelta(hours=1))

    candidates = await select_standalone_entry_candidates(
        [], _WINDOW_START, _NOW, db_session
    )

    assert candidates == []


async def test_select_standalone_entry_candidates_excludes_muted_tags(db_session):
    tag_id = await make_tag(db_session)
    entry_id = await make_entry(
        db_session, "muted-standalone", _NOW - timedelta(hours=1)
    )
    await set_news_entry_tag(entry_id, tag_id, db_session)

    candidates = await select_standalone_entry_candidates(
        [tag_id], _WINDOW_START, _NOW, db_session
    )

    assert candidates == []


async def test_select_standalone_entry_candidates_excludes_out_of_window_entries(
    db_session,
):
    tag_id = await make_tag(db_session)
    entry_id = await make_entry(db_session, "old-standalone", _NOW - timedelta(days=10))
    await set_news_entry_tag(entry_id, tag_id, db_session)

    candidates = await select_standalone_entry_candidates(
        [], _WINDOW_START, _NOW, db_session
    )

    assert candidates == []


async def test_count_new_candidate_groups_counts_groups_with_a_post_cutoff_member(
    db_session,
):
    tag_id = await make_tag(db_session)
    entry_id = await make_entry(
        db_session, "new-in-group", _NOW - timedelta(minutes=30)
    )
    await create_news_group("Fresh story", tag_id, [entry_id], db_session)

    count = await count_new_candidate_groups([], _NOW - timedelta(hours=1), db_session)

    assert count == 1


async def test_count_new_candidate_groups_excludes_groups_with_no_post_cutoff_member(
    db_session,
):
    tag_id = await make_tag(db_session)
    entry_id = await make_entry(db_session, "old-in-group", _NOW - timedelta(hours=10))
    await create_news_group("Stale story", tag_id, [entry_id], db_session)

    count = await count_new_candidate_groups([], _NOW - timedelta(hours=1), db_session)

    assert count == 0


async def test_count_new_candidate_groups_excludes_muted_tags(db_session):
    tag_id = await make_tag(db_session)
    entry_id = await make_entry(
        db_session, "muted-new-group", _NOW - timedelta(minutes=30)
    )
    await create_news_group("Fresh story", tag_id, [entry_id], db_session)

    count = await count_new_candidate_groups(
        [tag_id], _NOW - timedelta(hours=1), db_session
    )

    assert count == 0


async def test_count_new_candidate_standalone_entries_counts_post_cutoff_entries(
    db_session,
):
    tag_id = await make_tag(db_session)
    entry_id = await make_entry(
        db_session, "new-standalone", _NOW - timedelta(minutes=30)
    )
    await set_news_entry_tag(entry_id, tag_id, db_session)

    count = await count_new_candidate_standalone_entries(
        [], _NOW - timedelta(hours=1), db_session
    )

    assert count == 1


async def test_count_new_candidate_standalone_entries_excludes_grouped_entries(
    db_session,
):
    tag_id = await make_tag(db_session)
    entry_id = await make_entry(db_session, "grouped-new", _NOW - timedelta(minutes=30))
    await set_news_entry_tag(entry_id, tag_id, db_session)
    await create_news_group("A story", tag_id, [entry_id], db_session)

    count = await count_new_candidate_standalone_entries(
        [], _NOW - timedelta(hours=1), db_session
    )

    assert count == 0


async def test_select_summary_status_returns_the_current_status(db_session, user_id):
    now = datetime(2026, 9, 20, 12, 0, tzinfo=UTC)
    summary = Summary(
        user_id=user_id, window_start=now - timedelta(hours=12), window_end=now
    )
    db_session.add(summary)
    await db_session.commit()
    await db_session.refresh(summary)

    status = await select_summary_status(summary.id, db_session)

    assert status == SummaryStatus.PENDING


async def test_select_summary_status_returns_none_for_an_unknown_id(db_session):
    status = await select_summary_status(
        "00000000-0000-0000-0000-000000000000", db_session
    )

    assert status is None


async def test_reassign_summary_topic_tag_repoints_topic_to_target(db_session, user_id):
    # Both tags share the "Politics" category, so create it once and use
    # insert_tag directly -- make_tag always creates a fresh category, and
    # calling it twice with the same category_name would collide on
    # tag_categories' unique name constraint.
    category = await insert_tag_category("Politics", db_session)
    source_tag_id = (await insert_tag("US Politics", category.id, db_session)).id
    target_tag_id = (await insert_tag("Politics", category.id, db_session)).id
    summary = await insert_summary(user_id, _WINDOW_START, _NOW, db_session)
    await insert_summary_topics(
        summary.id,
        [
            {
                "position": 0,
                "tag_id": source_tag_id,
                "text": "Some paragraph",
                "entry_ids": [],
            }
        ],
        db_session,
    )

    await reassign_summary_topic_tag(source_tag_id, target_tag_id, db_session)

    result = await db_session.execute(
        select(SummaryTopic.tag_id).where(SummaryTopic.summary_id == summary.id)
    )
    assert result.scalar_one() == target_tag_id


async def test_reassign_summary_topic_tag_is_a_noop_when_source_has_no_topics(
    db_session,
):
    # See the previous test for why this doesn't use make_tag for both tags.
    category = await insert_tag_category("Politics", db_session)
    source_tag_id = (await insert_tag("US Politics", category.id, db_session)).id
    target_tag_id = (await insert_tag("Politics", category.id, db_session)).id

    await reassign_summary_topic_tag(source_tag_id, target_tag_id, db_session)


async def test_delete_summary_topics_by_tag_id_deletes_topics_and_cascades_entries(
    db_session, user_id
):
    tag_id = await make_tag(db_session, "US Sports", "Sports")
    entry_id = await make_entry(db_session, "ext-summary-topic-a", _NOW)
    summary = await insert_summary(user_id, _WINDOW_START, _NOW, db_session)
    await insert_summary_topics(
        summary.id,
        [
            {
                "position": 0,
                "tag_id": tag_id,
                "text": "Some paragraph",
                "entry_ids": [entry_id],
            }
        ],
        db_session,
    )
    topic_ids_result = await db_session.execute(
        select(SummaryTopic.id).where(SummaryTopic.summary_id == summary.id)
    )
    [topic_id] = topic_ids_result.scalars().all()

    deleted_count = await delete_summary_topics_by_tag_id(tag_id, db_session)

    assert deleted_count == 1
    remaining = await db_session.execute(
        select(SummaryTopic).where(SummaryTopic.summary_id == summary.id)
    )
    assert remaining.first() is None
    entry_rows = await db_session.execute(
        select(summary_topic_entries).where(
            summary_topic_entries.c.summary_topic_id == topic_id
        )
    )
    assert entry_rows.first() is None


async def test_delete_summary_topics_by_tag_id_is_a_noop_when_tag_has_no_topics(
    db_session,
):
    tag_id = await make_tag(db_session, "US Sports", "Sports")

    assert await delete_summary_topics_by_tag_id(tag_id, db_session) == 0


async def _add_summary(
    db_session, user_id, status, created_at, kind=SummaryKind.ON_DEMAND
) -> str:
    summary = Summary(
        user_id=user_id,
        status=status,
        kind=kind,
        window_start=created_at - timedelta(hours=12),
        window_end=created_at,
        created_at=created_at,
    )
    db_session.add(summary)
    await db_session.commit()
    return summary.id


async def test_count_summaries_since_counts_pending_and_completed(db_session, user_id):
    since = datetime(2026, 11, 1, tzinfo=UTC)
    await _add_summary(db_session, user_id, SummaryStatus.PENDING, since)
    await _add_summary(
        db_session, user_id, SummaryStatus.COMPLETED, since + timedelta(days=3)
    )

    assert await count_summaries_since(user_id, since, db_session) == 2


async def test_count_summaries_since_ignores_failed_summaries(db_session, user_id):
    since = datetime(2026, 11, 1, tzinfo=UTC)
    await _add_summary(
        db_session, user_id, SummaryStatus.FAILED, since + timedelta(days=1)
    )

    assert await count_summaries_since(user_id, since, db_session) == 0


async def test_count_summaries_since_ignores_summaries_before_since(
    db_session, user_id
):
    since = datetime(2026, 11, 1, tzinfo=UTC)
    await _add_summary(
        db_session, user_id, SummaryStatus.COMPLETED, since - timedelta(seconds=1)
    )

    assert await count_summaries_since(user_id, since, db_session) == 0


async def test_count_summaries_since_ignores_other_users(db_session, user_id):
    since = datetime(2026, 11, 1, tzinfo=UTC)
    await _add_summary(db_session, user_id, SummaryStatus.COMPLETED, since)

    assert await count_summaries_since(uuid.uuid4(), since, db_session) == 0


async def test_insert_summary_defaults_to_on_demand(db_session, user_id):
    summary = await insert_summary(user_id, _WINDOW_START, _NOW, db_session)

    row = await db_session.get(Summary, summary.id)
    assert row.kind == SummaryKind.ON_DEMAND


async def test_insert_summary_can_insert_a_newsletter_summary(db_session, user_id):
    summary = await insert_summary(
        user_id, _WINDOW_START, _NOW, db_session, kind=SummaryKind.NEWSLETTER
    )

    row = await db_session.get(Summary, summary.id)
    assert row.kind == SummaryKind.NEWSLETTER


async def test_count_summaries_since_ignores_newsletter_summaries(db_session, user_id):
    since = datetime(2026, 11, 1, tzinfo=UTC)
    await _add_summary(
        db_session, user_id, SummaryStatus.COMPLETED, since, SummaryKind.NEWSLETTER
    )
    await _add_summary(
        db_session,
        user_id,
        SummaryStatus.PENDING,
        since + timedelta(hours=1),
        SummaryKind.NEWSLETTER,
    )

    assert await count_summaries_since(user_id, since, db_session) == 0


async def test_select_latest_summary_skips_a_newer_newsletter_summary(
    db_session, user_id
):
    on_demand_id = await _add_summary(
        db_session, user_id, SummaryStatus.COMPLETED, _NOW - timedelta(hours=1)
    )
    await _add_summary(
        db_session, user_id, SummaryStatus.COMPLETED, _NOW, SummaryKind.NEWSLETTER
    )

    latest = await select_latest_summary(user_id, db_session)

    assert latest is not None
    assert latest.id == on_demand_id


async def test_select_latest_summary_returns_none_when_only_newsletters_exist(
    db_session, user_id
):
    await _add_summary(
        db_session, user_id, SummaryStatus.COMPLETED, _NOW, SummaryKind.NEWSLETTER
    )

    assert await select_latest_summary(user_id, db_session) is None


async def test_select_pending_summary_ignores_a_pending_newsletter_summary(
    db_session, user_id
):
    await _add_summary(
        db_session, user_id, SummaryStatus.PENDING, _NOW, SummaryKind.NEWSLETTER
    )

    assert await select_pending_summary(user_id, db_session) is None


async def test_select_summary_topics_with_sources_returns_topics_in_order(
    db_session, user_id
):
    f1_tag = await make_tag(db_session, "Formula 1", "Motorsport")
    vote_tag = await make_tag(db_session, "Elections", "Politics")
    older = await make_entry(db_session, "ext-older", _NOW - timedelta(hours=3))
    newer = await make_entry(db_session, "ext-newer", _NOW - timedelta(hours=1))
    vote = await make_entry(db_session, "ext-vote", _NOW - timedelta(hours=2))
    summary = await insert_summary(
        user_id, _WINDOW_START, _NOW, db_session, kind=SummaryKind.NEWSLETTER
    )
    await insert_summary_topics(
        summary.id,
        [
            {
                "position": 1,
                "tag_id": vote_tag,
                "text": "Votes were counted.",
                "entry_ids": [vote],
            },
            {
                "position": 0,
                "tag_id": f1_tag,
                "text": "A race happened.",
                "entry_ids": [older, newer],
            },
        ],
        db_session,
    )

    topics = await select_summary_topics_with_sources(summary.id, db_session)

    assert [(t.position, t.tag_title, t.text) for t in topics] == [
        (0, "Formula 1", "A race happened."),
        (1, "Elections", "Votes were counted."),
    ]
    assert [(s.title, s.url, s.source_name) for s in topics[0].sources] == [
        ("Story ext-newer", "https://example.com/ext-newer", "Test Source ext-newer"),
        ("Story ext-older", "https://example.com/ext-older", "Test Source ext-older"),
    ]


async def test_select_summary_topics_with_sources_is_empty_without_topics(
    db_session, user_id
):
    summary = await insert_summary(user_id, _WINDOW_START, _NOW, db_session)

    assert await select_summary_topics_with_sources(summary.id, db_session) == []


async def test_select_summary_window_returns_the_stored_window(db_session, user_id):
    summary = await insert_summary(user_id, _WINDOW_START, _NOW, db_session)

    assert await select_summary_window(summary.id, db_session) == (
        _WINDOW_START,
        _NOW,
    )


async def test_select_summary_window_returns_none_for_an_unknown_id(db_session):
    assert await select_summary_window(str(uuid.uuid4()), db_session) is None
