"""Integration tests for `api/crud/user_feed.py` (the `user_feed_items`
cache table backing `GET /news`).

Run against real Postgres (see tests/integration/conftest.py and
tests/integration/api/conftest.py for the persisted `test_user` fixture).
`item_id` carries no foreign key (it's a `NewsGroup.id` or
`NewsEntryModel.id`, and the table doesn't care which -- same convention
as `api.crud.news.select_all_news_feed_item_ids`'s `item_key`), so these
tests use plain string ids rather than persisting real news entries.
`test_user`'s own teardown deletes the `User` row, which cascades to
`user_feed_items` via its foreign key, so no extra cleanup is needed here.
"""

from api.crud.user_feed import (
    count_user_feed_cache,
    replace_user_feed_cache,
    select_user_feed_cache_page,
)


async def test_replace_feed_cache_stores_items_in_rank_order(db_session, test_user):
    await replace_user_feed_cache(
        test_user.id, ["item-a", "item-b", "item-c"], db_session
    )

    page = await select_user_feed_cache_page(test_user.id, 10, 0, db_session)

    assert page == ["item-a", "item-b", "item-c"]


async def test_replace_feed_cache_overwrites_previous_rows(db_session, test_user):
    await replace_user_feed_cache(test_user.id, ["old-1", "old-2"], db_session)

    await replace_user_feed_cache(test_user.id, ["new-1"], db_session)

    page = await select_user_feed_cache_page(test_user.id, 10, 0, db_session)
    assert page == ["new-1"]


async def test_replace_feed_cache_with_empty_list_clears_existing_rows(
    db_session, test_user
):
    await replace_user_feed_cache(test_user.id, ["item-a"], db_session)

    await replace_user_feed_cache(test_user.id, [], db_session)

    assert await select_user_feed_cache_page(test_user.id, 10, 0, db_session) == []
    assert await count_user_feed_cache(test_user.id, db_session) == 0


async def test_select_user_feed_cache_page_respects_limit_and_offset(
    db_session, test_user
):
    await replace_user_feed_cache(
        test_user.id, ["item-a", "item-b", "item-c"], db_session
    )

    page = await select_user_feed_cache_page(test_user.id, 1, 1, db_session)

    assert page == ["item-b"]


async def test_count_user_feed_cache_counts_every_row_regardless_of_page_size(
    db_session, test_user
):
    await replace_user_feed_cache(
        test_user.id, ["item-a", "item-b", "item-c"], db_session
    )

    assert await count_user_feed_cache(test_user.id, db_session) == 3
