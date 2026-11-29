"""Integration tests for `api/domains/ranking/crud/user_feed.py` (the `user_feed_items`
cache table backing `GET /news`).

Run against real Postgres (see tests/integration/conftest.py and
tests/integration/api/conftest.py for the persisted `test_user` fixture).
`story_update_id` carries no foreign key (the same story update id as
`api.domains.ranking.crud.feed.build_ranked_feed_query`'s `item_key`), so these
tests use plain string ids rather than persisting real news entries.
`test_user`'s own teardown deletes the `User` row, which cascades to
`user_feed_items` via its foreign key, so no extra cleanup is needed here.
"""

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.ranking.crud.user_feed import (
    count_user_feed_cache,
    rebuild_user_feed_cache,
    replace_user_feed_cache,
    select_user_feed_cache_page,
)
from api.domains.stories.crud.bookmarks import insert_story_bookmark
from api.domains.stories.crud.updates import (
    insert_missing_story_updates,
    insert_story_update,
)
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import FeedType
from tests.integration.api.story_helpers import StoryWorld

_PUB_DATE = "2024-01-01T10:00:00Z"


async def _entry_id(external_id: str, db_session) -> str:
    [entry_id] = await select_news_entry_ids_by_external_ids([external_id], db_session)
    return entry_id


async def _make_paywalled_and_free_entries(db_session) -> tuple[str, str]:
    """Persists one entry from a paywalled source and one from a free
    source (not yet cached), returning their ids in that order."""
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
                title="Paywalled",
                link="https://example.com/paywalled-article",
                pub_date=_PUB_DATE,
                external_id="ext-paywalled",
            )
        ],
        paywalled_feed.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="Free",
                link="https://example.com/free-article",
                pub_date=_PUB_DATE,
                external_id="ext-free",
            )
        ],
        free_feed.id,
        db_session,
    )
    paywalled_id = await _entry_id("ext-paywalled", db_session)
    free_id = await _entry_id("ext-free", db_session)
    # Only tagged entries ever reach the feed, and only they get a story
    # update to be cached under.
    category = await insert_tag_category("Paywall test", db_session)
    tag = await insert_tag("Paywall test tag", category.id, db_session)
    await set_news_entry_tag(paywalled_id, tag.id, db_session)
    await set_news_entry_tag(free_id, tag.id, db_session)
    return paywalled_id, free_id


async def test_replace_feed_cache_stores_items_in_rank_order(db_session, test_user):
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(
        test_user.id, ["item-a", "item-b", "item-c"], db_session
    )

    page = await select_user_feed_cache_page(test_user.id, 10, 0, db_session)

    assert page == ["item-a", "item-b", "item-c"]


async def test_replace_feed_cache_overwrites_previous_rows(db_session, test_user):
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, ["old-1", "old-2"], db_session)

    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, ["new-1"], db_session)

    page = await select_user_feed_cache_page(test_user.id, 10, 0, db_session)
    assert page == ["new-1"]


async def test_replace_feed_cache_with_empty_list_clears_existing_rows(
    db_session, test_user
):
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, ["item-a"], db_session)

    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, [], db_session)

    assert await select_user_feed_cache_page(test_user.id, 10, 0, db_session) == []
    assert await count_user_feed_cache(test_user.id, db_session) == 0


async def test_select_user_feed_cache_page_respects_limit_and_offset(
    db_session, test_user
):
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(
        test_user.id, ["item-a", "item-b", "item-c"], db_session
    )

    page = await select_user_feed_cache_page(test_user.id, 1, 1, db_session)

    assert page == ["item-b"]


async def test_count_user_feed_cache_counts_every_row_regardless_of_page_size(
    db_session, test_user
):
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(
        test_user.id, ["item-a", "item-b", "item-c"], db_session
    )

    assert await count_user_feed_cache(test_user.id, db_session) == 3


async def test_select_user_feed_cache_page_filters_by_tag_id_for_standalone_entries(
    db_session, test_user
):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    sports = await insert_tag_category("Sports", db_session)
    football_tag = await insert_tag("Football", sports.id, db_session)
    tech = await insert_tag_category("Technology", db_session)
    ai_tag = await insert_tag("AI", tech.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date=_PUB_DATE,
                external_id="ext-a",
            ),
            NewsItem(
                title="B",
                link="https://example.com/b",
                pub_date=_PUB_DATE,
                external_id="ext-b",
            ),
        ],
        source.id,
        db_session,
    )
    football_entry_id = await _entry_id("ext-a", db_session)
    ai_entry_id = await _entry_id("ext-b", db_session)
    await set_news_entry_tag(football_entry_id, football_tag.id, db_session)
    await set_news_entry_tag(ai_entry_id, ai_tag.id, db_session)
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(
        test_user.id, [football_entry_id, ai_entry_id], db_session
    )

    page = await select_user_feed_cache_page(
        test_user.id, 10, 0, db_session, tag_id=football_tag.id
    )

    assert page == [football_entry_id]


async def test_select_user_feed_cache_page_filters_by_tag_id_for_grouped_entries(
    db_session, test_user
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
    football_tag = await insert_tag("Football", category.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date=_PUB_DATE,
                external_id="ext-a",
            ),
            NewsItem(
                title="B",
                link="https://example.com/b",
                pub_date=_PUB_DATE,
                external_id="ext-b",
            ),
        ],
        source.id,
        db_session,
    )
    entry_1_id = await _entry_id("ext-a", db_session)
    entry_2_id = await _entry_id("ext-b", db_session)
    await set_news_entry_tag(entry_1_id, football_tag.id, db_session)
    await set_news_entry_tag(entry_2_id, football_tag.id, db_session)
    group_id = await insert_story_update(
        "Shared story", football_tag.id, [entry_1_id, entry_2_id], db_session
    )
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, [group_id], db_session)

    page = await select_user_feed_cache_page(
        test_user.id, 10, 0, db_session, tag_id=football_tag.id
    )

    assert page == [group_id]


async def test_select_user_feed_cache_page_with_tag_id_matching_nothing_returns_empty(
    db_session, test_user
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
    football_tag = await insert_tag("Football", category.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date=_PUB_DATE,
                external_id="ext-a",
            )
        ],
        source.id,
        db_session,
    )
    entry_id = await _entry_id("ext-a", db_session)
    await set_news_entry_tag(entry_id, football_tag.id, db_session)
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, [entry_id], db_session)

    page = await select_user_feed_cache_page(
        test_user.id, 10, 0, db_session, tag_id="nonexistent-tag-id"
    )

    assert page == []


async def test_count_user_feed_cache_with_tag_id_counts_only_matching_items(
    db_session, test_user
):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    sports = await insert_tag_category("Sports", db_session)
    football_tag = await insert_tag("Football", sports.id, db_session)
    tech = await insert_tag_category("Technology", db_session)
    ai_tag = await insert_tag("AI", tech.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date=_PUB_DATE,
                external_id="ext-a",
            ),
            NewsItem(
                title="B",
                link="https://example.com/b",
                pub_date=_PUB_DATE,
                external_id="ext-b",
            ),
            NewsItem(
                title="C",
                link="https://example.com/c",
                pub_date=_PUB_DATE,
                external_id="ext-c",
            ),
        ],
        source.id,
        db_session,
    )
    entry_1_id = await _entry_id("ext-a", db_session)
    entry_2_id = await _entry_id("ext-b", db_session)
    entry_3_id = await _entry_id("ext-c", db_session)
    await set_news_entry_tag(entry_1_id, football_tag.id, db_session)
    await set_news_entry_tag(entry_2_id, football_tag.id, db_session)
    await set_news_entry_tag(entry_3_id, ai_tag.id, db_session)
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(
        test_user.id, [entry_1_id, entry_2_id, entry_3_id], db_session
    )

    assert (
        await count_user_feed_cache(test_user.id, db_session, tag_id=football_tag.id)
        == 2
    )
    assert await count_user_feed_cache(test_user.id, db_session, tag_id=ai_tag.id) == 1
    assert await count_user_feed_cache(test_user.id, db_session) == 3


async def test_select_user_feed_cache_page_excludes_fully_paywalled_standalone_entry(
    db_session, test_user
):
    paywalled_id, free_id = await _make_paywalled_and_free_entries(db_session)
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, [paywalled_id, free_id], db_session)

    page = await select_user_feed_cache_page(
        test_user.id, 10, 0, db_session, hide_paywalled=True
    )

    assert page == [free_id]


async def test_count_user_feed_cache_excludes_fully_paywalled_standalone_entry(
    db_session, test_user
):
    paywalled_id, free_id = await _make_paywalled_and_free_entries(db_session)
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, [paywalled_id, free_id], db_session)

    assert (
        await count_user_feed_cache(test_user.id, db_session, hide_paywalled=True) == 1
    )
    assert await count_user_feed_cache(test_user.id, db_session) == 2


async def test_select_user_feed_cache_page_excludes_a_fully_paywalled_group(
    db_session, test_user
):
    paywalled_source = await insert_news_source("Paywalled Source", True, db_session)
    paywalled_feed = await insert_news_feed(
        "Paywalled Feed",
        "https://example.com/paywalled.xml",
        FeedType.RSS,
        paywalled_source.id,
        db_session,
    )
    category = await insert_tag_category("Sports", db_session)
    football_tag = await insert_tag("Football", category.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date=_PUB_DATE,
                external_id="ext-a",
            ),
            NewsItem(
                title="B",
                link="https://example.com/b",
                pub_date=_PUB_DATE,
                external_id="ext-b",
            ),
        ],
        paywalled_feed.id,
        db_session,
    )
    entry_1_id = await _entry_id("ext-a", db_session)
    entry_2_id = await _entry_id("ext-b", db_session)
    group_id = await insert_story_update(
        "Shared story", football_tag.id, [entry_1_id, entry_2_id], db_session
    )
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, [group_id], db_session)

    page = await select_user_feed_cache_page(
        test_user.id, 10, 0, db_session, hide_paywalled=True
    )

    assert page == []
    assert (
        await count_user_feed_cache(test_user.id, db_session, hide_paywalled=True) == 0
    )


async def test_select_user_feed_cache_page_keeps_a_mixed_group(db_session, test_user):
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
    category = await insert_tag_category("Sports", db_session)
    football_tag = await insert_tag("Football", category.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date=_PUB_DATE,
                external_id="ext-a",
            )
        ],
        paywalled_feed.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="B",
                link="https://example.com/b",
                pub_date=_PUB_DATE,
                external_id="ext-b",
            )
        ],
        free_feed.id,
        db_session,
    )
    entry_1_id = await _entry_id("ext-a", db_session)
    entry_2_id = await _entry_id("ext-b", db_session)
    group_id = await insert_story_update(
        "Shared story", football_tag.id, [entry_1_id, entry_2_id], db_session
    )
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, [group_id], db_session)

    page = await select_user_feed_cache_page(
        test_user.id, 10, 0, db_session, hide_paywalled=True
    )

    assert page == [group_id]


async def test_rebuild_feed_cache_stores_the_ranked_items_in_order(
    db_session, test_user
):
    world = StoryWorld(db_session)
    tag = await world.tag("Cache Politics")
    older = await world.entry(tag, hours_old=20)
    newer = await world.entry(tag, hours_old=1)

    await insert_missing_story_updates(db_session)

    await rebuild_user_feed_cache(test_user.id, [], [], 10, db_session)

    assert await select_user_feed_cache_page(test_user.id, 10, 0, db_session) == [
        newer,
        older,
    ]


async def test_rebuild_feed_cache_keeps_only_the_top_limit_items(db_session, test_user):
    world = StoryWorld(db_session)
    tag = await world.tag("Cache Politics")
    await world.entry(tag, hours_old=30)
    middle = await world.entry(tag, hours_old=10)
    newest = await world.entry(tag, hours_old=1)

    await insert_missing_story_updates(db_session)

    await rebuild_user_feed_cache(test_user.id, [], [], 2, db_session)

    assert await select_user_feed_cache_page(test_user.id, 10, 0, db_session) == [
        newest,
        middle,
    ]
    assert await count_user_feed_cache(test_user.id, db_session) == 2


async def test_rebuild_feed_cache_replaces_the_old_rows(db_session, test_user):
    world = StoryWorld(db_session)
    tag = await world.tag("Cache Politics")
    entry = await world.entry(tag)
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, ["stale-1", "stale-2"], db_session)

    await insert_missing_story_updates(db_session)

    await rebuild_user_feed_cache(test_user.id, [], [], 10, db_session)

    assert await select_user_feed_cache_page(test_user.id, 10, 0, db_session) == [entry]


async def test_rebuild_feed_cache_leaves_out_muted_entities(db_session, test_user):
    world = StoryWorld(db_session)
    tag = await world.tag("Cache Politics")
    muted = await world.entry(tag)
    kept = await world.entry(tag)
    entity_id = await world.link_entity(muted, "Muted Person")

    await insert_missing_story_updates(db_session)

    await rebuild_user_feed_cache(test_user.id, [], [entity_id], 10, db_session)

    assert await select_user_feed_cache_page(test_user.id, 10, 0, db_session) == [kept]


async def test_a_saved_story_ranks_above_a_slightly_newer_one(db_session, test_user):
    """KER-242: saving a story adds `SAVED_STORY_WEIGHT` to its articles,
    more than the recency gap between a 1- and a 3-hour-old article."""
    world = StoryWorld(db_session)
    tag = await world.tag("Feed Politics")
    newer = await world.entry(tag, source="A", hours_old=1)
    saved = await world.entry(tag, source="B", hours_old=3)
    await insert_story_bookmark(test_user.id, saved, db_session)

    await rebuild_user_feed_cache(test_user.id, [], [], 10, db_session)

    assert await select_user_feed_cache_page(test_user.id, 10, 0, db_session) == [
        saved,
        newer,
    ]
