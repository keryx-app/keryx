"""Integration tests for `api/domains/engagement/crud/bookmarks.py` against a real
Postgres
instance -- the `on_conflict_do_update` upsert and the unique constraint it
targets can only be exercised for real, so these are integration tests, not
unit tests. See `tests/integration/conftest.py` for connection + cleanup and
`tests/integration/api/conftest.py` for the persisted `test_user` fixture.
"""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from api.domains.engagement.crud.bookmarks import (
    count_bookmarks_for_user,
    delete_bookmark,
    insert_bookmark,
    select_bookmark,
    select_bookmarked_entry_ids,
    select_bookmarked_entry_ids_for_entries,
)
from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from infrastructure.models.news import FeedType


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


async def test_insert_bookmark_creates_a_row(db_session, test_user, make_entry):
    entry_id = await make_entry("ext-1")

    item = await insert_bookmark(test_user.id, entry_id, db_session)

    assert item.news_entry_id == entry_id
    assert await select_bookmark(test_user.id, entry_id, db_session) == item


async def test_insert_bookmark_is_idempotent(db_session, test_user, make_entry):
    entry_id = await make_entry("ext-1")
    first = await insert_bookmark(test_user.id, entry_id, db_session)

    second = await insert_bookmark(test_user.id, entry_id, db_session)

    assert second.news_entry_id == first.news_entry_id
    # still exactly one row for this (user, entry)
    assert await count_bookmarks_for_user(test_user.id, db_session) == 1


async def test_select_bookmark_returns_none_when_not_bookmarked(
    db_session, test_user, make_entry
):
    entry_id = await make_entry("ext-1")

    assert await select_bookmark(test_user.id, entry_id, db_session) is None


async def test_select_bookmarked_entry_ids_orders_most_recent_first(
    db_session, test_user, make_entry
):
    first_entry = await make_entry("ext-first")
    second_entry = await make_entry("ext-second")
    await insert_bookmark(test_user.id, first_entry, db_session)
    await insert_bookmark(test_user.id, second_entry, db_session)

    entry_ids = await select_bookmarked_entry_ids(test_user.id, 20, 0, db_session)

    assert entry_ids == [second_entry, first_entry]


async def test_select_bookmarked_entry_ids_orders_oldest_first_when_sort_dir_is_asc(
    db_session, test_user, make_entry
):
    first_entry = await make_entry("ext-first")
    second_entry = await make_entry("ext-second")
    await insert_bookmark(test_user.id, first_entry, db_session)
    await insert_bookmark(test_user.id, second_entry, db_session)

    entry_ids = await select_bookmarked_entry_ids(
        test_user.id, 20, 0, db_session, sort_dir="asc"
    )

    assert entry_ids == [first_entry, second_entry]


async def test_select_bookmarked_entry_ids_respects_limit_and_offset(
    db_session, test_user, make_entry
):
    entries = [await make_entry(f"ext-{i}") for i in range(3)]
    for entry_id in entries:
        await insert_bookmark(test_user.id, entry_id, db_session)

    page = await select_bookmarked_entry_ids(test_user.id, 1, 1, db_session)

    assert page == [entries[1]]


async def test_count_bookmarks_for_user_only_counts_that_users_bookmarks(
    db_session, test_user, superuser, make_entry
):
    entry_id = await make_entry("ext-1")
    await insert_bookmark(test_user.id, entry_id, db_session)
    await insert_bookmark(superuser.id, entry_id, db_session)

    assert await count_bookmarks_for_user(test_user.id, db_session) == 1


async def test_delete_bookmark_removes_the_row(db_session, test_user, make_entry):
    entry_id = await make_entry("ext-1")
    await insert_bookmark(test_user.id, entry_id, db_session)

    await delete_bookmark(test_user.id, entry_id, db_session)

    assert await select_bookmark(test_user.id, entry_id, db_session) is None


async def test_delete_bookmark_is_a_no_op_when_no_bookmark_exists(
    db_session, test_user, make_entry
):
    entry_id = await make_entry("ext-1")

    await delete_bookmark(test_user.id, entry_id, db_session)

    assert await select_bookmark(test_user.id, entry_id, db_session) is None


async def test_delete_bookmark_only_removes_the_callers_bookmark(
    db_session, test_user, make_entry
):
    entry_id = await make_entry("ext-1")
    other_user_id = uuid4()
    await insert_bookmark(test_user.id, entry_id, db_session)

    await delete_bookmark(other_user_id, entry_id, db_session)

    assert await select_bookmark(test_user.id, entry_id, db_session) is not None


async def test_select_bookmarked_entry_ids_for_entries_returns_only_bookmarked_ones(
    db_session, test_user, make_entry
):
    bookmarked = await make_entry("ext-bookmarked")
    unbookmarked = await make_entry("ext-unbookmarked")
    await insert_bookmark(test_user.id, bookmarked, db_session)

    result = await select_bookmarked_entry_ids_for_entries(
        test_user.id, [bookmarked, unbookmarked], db_session
    )

    assert result == {bookmarked}


async def test_select_bookmarked_entry_ids_for_entries_empty_list_returns_empty_set(
    db_session, test_user
):
    assert (
        await select_bookmarked_entry_ids_for_entries(test_user.id, [], db_session)
        == set()
    )
