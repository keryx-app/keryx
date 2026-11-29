"""Integration tests for the feed read of story updates
(api/domains/ranking/crud/feed_updates.py) against a real Postgres.
"""

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.ranking.crud.feed_updates import select_story_updates_by_ids
from api.domains.stories.crud.updates import (
    insert_missing_story_updates,
    insert_story_update,
)
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import FeedType


async def _seed_entries(db, days: list[int], tag_title: str = "Europe Politics"):
    """Inserts one tagged entry per day in `days` (published 2026-11-<day>)
    and returns `(tag_id, entry_ids)` in the same order."""
    category = await insert_tag_category(f"{tag_title} category", db)
    tag = await insert_tag(tag_title, category.id, db)
    source = await insert_news_source(f"{tag_title} source", False, db)
    feed = await insert_news_feed(
        f"{tag_title} feed", "https://example.com/feed.xml", FeedType.RSS, source.id, db
    )
    external_ids = [f"{tag_title}-{day}" for day in days]
    await insert_news_entries(
        [
            NewsItem(
                title=f"Article from day {day}",
                link=f"https://example.com/{tag_title}/{day}",
                pub_date=f"2026-11-{day:02d}T00:00:00Z",
                external_id=external_id,
            )
            for day, external_id in zip(days, external_ids, strict=True)
        ],
        feed.id,
        db,
    )
    entry_ids = []
    for external_id in external_ids:
        [entry_id] = await select_news_entry_ids_by_external_ids([external_id], db)
        await set_news_entry_tag(entry_id, tag.id, db)
        entry_ids.append(entry_id)
    return tag.id, entry_ids


async def test_select_story_updates_by_ids_loads_tag_and_articles(
    db_session, test_user
):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3])
    group_id = await insert_story_update("Talks", tag_id, entry_ids[:2], db_session)
    await insert_missing_story_updates(db_session)

    updates = await select_story_updates_by_ids(
        [group_id, entry_ids[2], "unknown"], test_user.id, db_session
    )

    by_id = {story_update.id: story_update for story_update in updates}
    assert set(by_id) == {group_id, entry_ids[2]}
    assert by_id[group_id].headline == "Talks"
    assert by_id[group_id].tag.id == tag_id
    assert {entry.id for entry in by_id[group_id].entries} == set(entry_ids[:2])
    assert by_id[entry_ids[2]].headline is None
    assert [entry.id for entry in by_id[entry_ids[2]].entries] == [entry_ids[2]]


async def test_select_story_updates_by_ids_returns_nothing_for_no_ids(
    db_session, test_user
):
    assert await select_story_updates_by_ids([], test_user.id, db_session) == []
