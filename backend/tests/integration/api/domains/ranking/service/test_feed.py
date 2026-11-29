"""Integration tests for `list_news_for_user`'s `hide_paywalled` handling
(api/domains/ranking/service/feed.py).

The cache-level exclusion of fully-paywalled standalone entries and fully
paywalled groups is already covered by
tests/integration/api/domains/ranking/crud/test_user_feed.py -- these tests check the
one
thing only the service layer does: stripping paywalled entries out of a
*mixed* group's `entries` list while keeping the group itself (a mixed
group, by definition, still has at least one free entry, so it is never
excluded at the cache level).
"""

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.ranking.crud.user_feed import replace_user_feed_cache
from api.domains.ranking.service.feed import list_news_for_user
from api.domains.stories.crud.updates import (
    insert_missing_story_updates,
    insert_story_update,
)
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import FeedType

_PUB_DATE = "2024-01-01T10:00:00Z"


async def _entry_id(external_id: str, db_session) -> str:
    [entry_id] = await select_news_entry_ids_by_external_ids([external_id], db_session)
    return entry_id


async def _make_mixed_group(db_session) -> tuple[str, str, str]:
    """Persists a paywalled entry and a free entry, groups them, and
    returns (group_id, paywalled_entry_id, free_entry_id)."""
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
                title="Paywalled take",
                link="https://example.com/paywalled-take",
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
                title="Free take",
                link="https://example.com/free-take",
                pub_date=_PUB_DATE,
                external_id="ext-free",
            )
        ],
        free_feed.id,
        db_session,
    )
    paywalled_id = await _entry_id("ext-paywalled", db_session)
    free_id = await _entry_id("ext-free", db_session)
    group_id = await insert_story_update(
        "Shared story", football_tag.id, [paywalled_id, free_id], db_session
    )
    await insert_missing_story_updates(db_session)
    return group_id, paywalled_id, free_id


async def test_list_news_for_user_strips_paywalled_entries_from_a_mixed_group(
    db_session, test_user
):
    group_id, paywalled_id, free_id = await _make_mixed_group(db_session)
    await replace_user_feed_cache(test_user.id, [group_id], db_session)

    items, total = await list_news_for_user(
        test_user.id, 10, 0, db_session, hide_paywalled=True
    )

    assert total == 1
    [group] = items
    assert group.id == group_id
    assert [entry.id for entry in group.entries] == [free_id]


async def test_list_news_for_user_keeps_every_entry_when_hide_paywalled_is_false(
    db_session, test_user
):
    group_id, paywalled_id, free_id = await _make_mixed_group(db_session)
    await replace_user_feed_cache(test_user.id, [group_id], db_session)

    items, total = await list_news_for_user(test_user.id, 10, 0, db_session)

    assert total == 1
    [group] = items
    assert {entry.id for entry in group.entries} == {paywalled_id, free_id}
