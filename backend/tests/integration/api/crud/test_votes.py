"""Integration tests for `api/crud/votes.py` (and the `news_entry_exists`
helper in `api/crud/news.py`) against a real Postgres instance -- the
`on_conflict_do_update` upsert and the unique constraint it targets can only
be exercised for real, so these are integration tests, not unit tests. See
`tests/integration/conftest.py` for connection + cleanup and
`tests/integration/api/conftest.py` for the persisted `test_user` fixture.
"""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
    news_entry_exists,
    select_news_entry_ids_by_external_ids,
)
from api.crud.votes import (
    VoteItem,
    delete_vote,
    select_vote,
    select_votes_for_entries,
    upsert_vote,
)
from infrastructure.models.news import FeedType
from infrastructure.models.user import VoteType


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


@pytest.fixture
def make_entry(db_session, feed_id):
    async def _make_entry(external_id: str) -> str:
        item = NewsItem(
            title="A News Title",
            link=f"https://example.com/{external_id}",
            pub_date=datetime(2024, 1, 1, 10, 0, 0, tzinfo=UTC),
            external_id=external_id,
        )
        await insert_news_entries([item], feed_id, db_session)
        [entry_id] = await select_news_entry_ids_by_external_ids(
            [external_id], db_session
        )
        return entry_id

    return _make_entry


async def test_news_entry_exists_true_for_persisted_entry(db_session, make_entry):
    entry_id = await make_entry("ext-1")

    assert await news_entry_exists(entry_id, db_session) is True


async def test_news_entry_exists_false_for_unknown_id(db_session):
    assert (
        await news_entry_exists("00000000-0000-0000-0000-000000000000", db_session)
        is False
    )


async def test_upsert_vote_inserts_when_no_vote_exists(
    db_session, test_user, make_entry
):
    entry_id = await make_entry("ext-1")

    item = await upsert_vote(test_user.id, entry_id, VoteType.UPVOTE, db_session)

    assert item == VoteItem(news_entry_id=entry_id, vote_type=VoteType.UPVOTE)
    assert await select_vote(test_user.id, entry_id, db_session) == item


async def test_upsert_vote_updates_existing_row_in_place(
    db_session, test_user, make_entry
):
    entry_id = await make_entry("ext-1")
    await upsert_vote(test_user.id, entry_id, VoteType.UPVOTE, db_session)

    item = await upsert_vote(test_user.id, entry_id, VoteType.DOWNVOTE, db_session)

    assert item.vote_type == VoteType.DOWNVOTE
    # still exactly one row for this (user, entry)
    votes = await select_votes_for_entries(test_user.id, [entry_id], db_session)
    assert votes == {entry_id: VoteType.DOWNVOTE}


async def test_select_vote_returns_none_when_user_has_not_voted(
    db_session, test_user, make_entry
):
    entry_id = await make_entry("ext-1")

    assert await select_vote(test_user.id, entry_id, db_session) is None


async def test_select_votes_for_entries_only_returns_voted_entries(
    db_session, test_user, make_entry
):
    voted = await make_entry("ext-voted")
    unvoted = await make_entry("ext-unvoted")
    await upsert_vote(test_user.id, voted, VoteType.UPVOTE, db_session)

    result = await select_votes_for_entries(test_user.id, [voted, unvoted], db_session)

    assert result == {voted: VoteType.UPVOTE}


async def test_select_votes_for_entries_empty_list_returns_empty_dict(
    db_session, test_user
):
    assert await select_votes_for_entries(test_user.id, [], db_session) == {}


async def test_delete_vote_removes_the_row(db_session, test_user, make_entry):
    entry_id = await make_entry("ext-1")
    await upsert_vote(test_user.id, entry_id, VoteType.UPVOTE, db_session)

    await delete_vote(test_user.id, entry_id, db_session)

    assert await select_vote(test_user.id, entry_id, db_session) is None


async def test_delete_vote_is_a_no_op_when_no_vote_exists(
    db_session, test_user, make_entry
):
    entry_id = await make_entry("ext-1")

    await delete_vote(test_user.id, entry_id, db_session)

    assert await select_vote(test_user.id, entry_id, db_session) is None


async def test_delete_vote_only_removes_the_callers_vote(
    db_session, test_user, make_entry
):
    entry_id = await make_entry("ext-1")
    other_user_id = uuid4()
    await upsert_vote(test_user.id, entry_id, VoteType.UPVOTE, db_session)

    await delete_vote(other_user_id, entry_id, db_session)

    assert await select_vote(test_user.id, entry_id, db_session) is not None
