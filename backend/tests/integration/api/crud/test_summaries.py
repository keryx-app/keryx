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
    select_group_candidates,
    select_standalone_entry_candidates,
    select_summary_status,
)
from api.crud.tags import insert_tag, insert_tag_category, set_news_entry_tag
from infrastructure.models.news import FeedType, NewsEntryModel
from infrastructure.models.summary import Summary, SummaryStatus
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
