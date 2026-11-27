"""Integration test for api.services.story_candidates.compute_story_candidates
against a real database."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
    select_news_entry_ids_by_external_ids,
    set_news_entry_content,
)
from api.crud.stories import (
    insert_story_update,
    merge_stories,
    set_news_entry_embedding,
    upsert_standalone_story_update,
)
from api.crud.tags import insert_tag, insert_tag_category, set_news_entry_tag
from api.services.story_candidates import (
    STORY_BOOST,
    compute_importance,
    compute_story_candidates,
)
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


async def test_compute_story_candidates_scores_each_update_with_its_story_boost(
    db_session,
):
    category = await insert_tag_category("Compute Category", db_session)
    politics = (await insert_tag("Compute Politics", category.id, db_session)).id
    economy = (await insert_tag("Compute Economy", category.id, db_session)).id
    feeds = []
    for name in ("Src A", "Src B", "Src C", "Src D"):
        source = await insert_news_source(name, False, db_session)
        feed = await insert_news_feed(
            name, f"https://example.com/{name}.xml", FeedType.RSS, source.id, db_session
        )
        feeds.append(feed.id)

    vector = [1.0, 0.0, 0.0]
    # One story: an old update (outside the 72 h window) and a fresh one.
    old_a = await _entry(db_session, feeds[0], "c-old-a", politics, 100, vector)
    old_b = await _entry(db_session, feeds[1], "c-old-b", politics, 100, vector)
    resigns = await insert_story_update("Resigns", politics, [old_a, old_b], db_session)
    new_c = await _entry(db_session, feeds[2], "c-new-c", economy, 2, vector)
    new_d = await _entry(db_session, feeds[3], "c-new-d", economy, 3, vector)
    rejoins = await insert_story_update("Rejoins", economy, [new_c, new_d], db_session)
    await merge_stories(resigns, [rejoins], db_session)
    lone = await _entry(db_session, feeds[0], "c-lone", economy, 1, [0.0, 1.0, 0.0])

    now = datetime.now(UTC)
    written = await compute_story_candidates(now, db_session)

    result = await db_session.execute(select(StoryCandidate))
    rows = {row.story_update_id: row for row in result.scalars().all()}
    assert written == 2
    assert set(rows) == {rejoins, lone}
    assert rows[rejoins].candidate_id == rejoins
    assert rows[rejoins].story_id == resigns
    assert rows[rejoins].publisher_count == 2
    # Its own 2 publishers plus a boost from the old update's 2.
    reference = 3.0
    expected = compute_importance(2, reference) + STORY_BOOST * compute_importance(
        2, reference
    )
    assert rows[rejoins].importance == pytest.approx(min(1.0, expected))
    assert rows[lone].story_id == lone
    assert rows[lone].publisher_count == 1
    assert rows[lone].importance == 0.5
    assert rows[lone].computed_at == now
