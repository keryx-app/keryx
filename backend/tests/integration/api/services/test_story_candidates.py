"""Integration test for api.services.story_candidates.compute_story_candidates
against a real database."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
    select_news_entry_ids_by_external_ids,
    set_news_entry_content,
)
from api.crud.news_groups import create_news_group, set_news_entry_embedding
from api.crud.stories import (
    sync_story_update_with_group,
    upsert_standalone_story_update,
)
from api.crud.tags import insert_tag, insert_tag_category, set_news_entry_tag
from api.services.story_candidates import compute_story_candidates
from infrastructure.models.news import FeedType, StoryCandidate


async def _entry(
    db, feed_id: str, external_id: str, tag_id: str, hours_old: float, embedding
):
    item = NewsItem(
        title="A headline",
        link=f"https://example.com/{external_id}",
        pub_date=datetime.now(UTC) - timedelta(hours=hours_old),
        external_id=external_id,
    )
    await insert_news_entries([item], feed_id, db)
    [entry_id] = await select_news_entry_ids_by_external_ids([external_id], db)
    await set_news_entry_tag(entry_id, tag_id, db)
    await upsert_standalone_story_update(entry_id, tag_id, db)
    await set_news_entry_content(entry_id, "Body text", db)
    await set_news_entry_embedding(entry_id, embedding, db)
    return entry_id


async def test_compute_story_candidates_merges_and_scores_recent_stories(db_session):
    category = await insert_tag_category("Compute Category", db_session)
    politics = (await insert_tag("Compute Politics", category.id, db_session)).id
    economy = (await insert_tag("Compute Economy", category.id, db_session)).id
    feeds = []
    for name in ("Src A", "Src B", "Src C"):
        source = await insert_news_source(name, False, db_session)
        feed = await insert_news_feed(
            name, f"https://example.com/{name}.xml", FeedType.RSS, source.id, db_session
        )
        feeds.append(feed.id)

    same_event = [1.0, 0.0, 0.0]
    p1 = await _entry(db_session, feeds[0], "c-p1", politics, 2, same_event)
    p2 = await _entry(db_session, feeds[1], "c-p2", politics, 3, same_event)
    group_id = await create_news_group("Event", politics, [p1, p2], db_session)
    await sync_story_update_with_group(group_id, db_session)
    economy_story = await _entry(db_session, feeds[2], "c-e1", economy, 1, same_event)
    other = await _entry(db_session, feeds[0], "c-o1", economy, 1, [0.0, 1.0, 0.0])
    await _entry(db_session, feeds[0], "c-old", politics, 100, [0.0, 0.0, 1.0])

    now = datetime.now(UTC)
    written = await compute_story_candidates(now, db_session)

    result = await db_session.execute(select(StoryCandidate))
    rows = {row.item_id: row for row in result.scalars().all()}
    assert written == 3
    assert set(rows) == {group_id, economy_story, other}
    assert rows[group_id].candidate_id == rows[economy_story].candidate_id == group_id
    assert rows[group_id].publisher_count == 3
    assert rows[group_id].importance == 1.0
    assert rows[other].candidate_id == other
    assert rows[other].publisher_count == 1
    assert rows[other].importance == 0.5
    assert rows[other].computed_at == now
