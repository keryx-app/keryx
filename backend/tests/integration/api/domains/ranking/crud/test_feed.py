"""Integration tests for `insert_news_entries` (api/domains/ranking/crud/feed.py).

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so that the upsert-on-conflict behavior
enforced by migration `e1ae89d33414` (unique `news_entries.url`, replacing the
old unique `external_id`) -- and, for the count/select-by-source-ids functions,
the actual tag-membership filtering, `ORDER BY date DESC`, and `LIMIT`/`OFFSET`
behavior -- is exercised for real, rather than assumed via a mock.
"""

from datetime import UTC, datetime

import pytest

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import (
    insert_news_feed,
    insert_news_source,
)
from api.domains.news.types import NewsItem
from api.domains.ranking.crud.feed import build_ranked_feed_query
from api.domains.stories.crud.updates import (
    insert_missing_story_updates,
    insert_story_update,
)
from api.domains.stories.crud.views import story_update_exists
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import FeedType
from tests.integration.api.story_helpers import StoryWorld


def make_news_item(
    external_id: str,
    title: str = "A News Title",
    pub_date: datetime = datetime(2024, 1, 1, 10, 0, 0, tzinfo=UTC),
) -> NewsItem:
    return NewsItem(
        title=title,
        link=f"https://example.com/articles/{external_id}",
        pub_date=pub_date,
        external_id=external_id,
    )


async def ranked_feed_ids(db_session, user_id, muted_entity_ids=(), limit=None):
    await insert_missing_story_updates(db_session)
    query = build_ranked_feed_query([], user_id, muted_entity_ids, limit)
    return [row.item_key for row in await db_session.execute(query)]


@pytest.fixture
async def feed_id(db_session) -> str:
    """A persisted `NewsFeed` id, since `news_entries.news_feed_id` is not null."""
    news_source = await insert_news_source("Reuters Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    return source.id


async def test_build_ranked_feed_query_returns_every_matching_item(db_session, feed_id):
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    for i in range(3):
        await insert_news_entries([make_news_item(f"ext-{i}")], feed_id, db_session)
    entry_ids = await select_news_entry_ids_by_external_ids(
        ["ext-0", "ext-1", "ext-2"], db_session
    )
    for entry_id in entry_ids:
        await set_news_entry_tag(entry_id, tag.id, db_session)

    item_ids = await ranked_feed_ids(db_session, "00000000-0000-0000-0000-000000000000")

    assert set(item_ids) == set(entry_ids)


async def test_build_ranked_feed_query_collapses_a_group_into_one_key(
    db_session, feed_id
):
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    items = [make_news_item("ext-a"), make_news_item("ext-b")]
    await insert_news_entries(items, feed_id, db_session)
    entry_ids = await select_news_entry_ids_by_external_ids(
        ["ext-a", "ext-b"], db_session
    )
    for entry_id in entry_ids:
        await set_news_entry_tag(entry_id, tag.id, db_session)
    group_id = await insert_story_update("Group title", tag.id, entry_ids, db_session)

    item_ids = await ranked_feed_ids(db_session, "00000000-0000-0000-0000-000000000000")

    assert item_ids == [group_id]


async def test_story_update_exists_for_a_shared_story_update_id(db_session, feed_id):
    category = await insert_tag_category("Sports", db_session)
    tag = await insert_tag("Football", category.id, db_session)
    await insert_news_entries([make_news_item("ext-story-group")], feed_id, db_session)
    [entry_id] = await select_news_entry_ids_by_external_ids(
        ["ext-story-group"], db_session
    )
    group_id = await insert_story_update("A story", tag.id, [entry_id], db_session)

    assert await story_update_exists(group_id, db_session) is True


async def test_story_update_exists_for_a_standalone_entrys_update_only(
    db_session, feed_id
):
    category = await insert_tag_category("Sports", db_session)
    tag = await insert_tag("Football", category.id, db_session)
    await insert_news_entries(
        [make_news_item("ext-story-entry"), make_news_item("ext-untagged")],
        feed_id,
        db_session,
    )
    [entry_id] = await select_news_entry_ids_by_external_ids(
        ["ext-story-entry"], db_session
    )
    [untagged_id] = await select_news_entry_ids_by_external_ids(
        ["ext-untagged"], db_session
    )
    await set_news_entry_tag(entry_id, tag.id, db_session)
    await insert_missing_story_updates(db_session)

    assert await story_update_exists(entry_id, db_session) is True
    assert await story_update_exists(untagged_id, db_session) is False


async def test_story_update_exists_is_false_for_an_unknown_id(db_session):
    assert (
        await story_update_exists("00000000-0000-0000-0000-000000000000", db_session)
        is False
    )


async def test_build_ranked_feed_query_drops_stories_with_a_muted_entity(
    db_session, test_user
):
    """A muted entity on one article removes its whole story: the standalone
    entry, and the group that holds a matching article. Other stories stay."""
    world = StoryWorld(db_session)
    tag = await world.tag("Feed Politics")
    standalone = await world.entry(tag)
    grouped_muted = await world.entry(tag, source="Source B")
    grouped_clean = await world.entry(tag, source="Source C")
    group_id = await world.group("Story", tag, [grouped_muted, grouped_clean])
    kept = await world.entry(tag)
    muted_entity = await world.link_entity(standalone, "Muted Person")
    await world.link_entity(grouped_muted, "Muted Person")
    await world.link_entity(kept, "Someone Else")

    item_ids = await ranked_feed_ids(
        db_session, test_user.id, muted_entity_ids=[muted_entity]
    )

    assert item_ids == [kept]
    assert group_id not in item_ids


async def test_build_ranked_feed_query_keeps_everything_without_muted_entities(
    db_session, test_user
):
    world = StoryWorld(db_session)
    tag = await world.tag("Feed Politics")
    entry = await world.entry(tag)
    await world.link_entity(entry, "Someone")

    item_ids = await ranked_feed_ids(db_session, test_user.id)

    assert item_ids == [entry]


async def test_build_ranked_feed_query_ranks_from_zero_newest_first(
    db_session, test_user
):
    """With equal preferences, recency decides: the newest story ranks 0."""
    world = StoryWorld(db_session)
    tag = await world.tag("Feed Politics")
    oldest = await world.entry(tag, hours_old=30)
    middle = await world.entry(tag, hours_old=10)
    newest = await world.entry(tag, hours_old=1)

    await insert_missing_story_updates(db_session)
    rows = (await db_session.execute(build_ranked_feed_query([], test_user.id))).all()

    assert [(row.item_key, row.rank) for row in rows] == [
        (newest, 0),
        (middle, 1),
        (oldest, 2),
    ]


async def test_build_ranked_feed_query_limit_keeps_the_top_items(db_session, test_user):
    world = StoryWorld(db_session)
    tag = await world.tag("Feed Politics")
    await world.entry(tag, hours_old=30)
    middle = await world.entry(tag, hours_old=10)
    newest = await world.entry(tag, hours_old=1)

    item_ids = await ranked_feed_ids(db_session, test_user.id, limit=2)

    assert item_ids == [newest, middle]
