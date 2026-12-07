"""Integration tests for api/domains/ranking/crud/candidates.py.

`top_story_candidates.tag_id` cascades on tag delete, so the shared `db_session`
fixture's `delete(Tag)` clears this table between tests too.
"""

from datetime import UTC, datetime, timedelta

import pytest

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
    set_news_entry_content,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.ranking.crud.candidates import (
    replace_top_story_candidates,
    select_story_entries,
    select_story_publisher_counts,
    select_story_timelines,
    select_top_candidates_computed_at,
    select_top_story_candidates,
)
from api.domains.stories.crud.grouping import set_news_entry_embedding
from api.domains.stories.crud.overview import update_story_overview
from api.domains.stories.crud.updates import (
    insert_story_update,
    merge_stories,
    update_story_title,
    upsert_standalone_story_update,
)
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import FeedType
from tests.integration.api.story_helpers import StoryWorld, candidate_row


@pytest.fixture
async def tag_ids(db_session) -> tuple[str, str]:
    category = await insert_tag_category("Story Test Category", db_session)
    politics = await insert_tag("Story Politics", category.id, db_session)
    economy = await insert_tag("Story Economy", category.id, db_session)
    return politics.id, economy.id


@pytest.fixture
def make_entry(db_session):
    """Factory: persists one entry from `source` (created on first use, with
    the given paywall flag), `hours_old` hours before now, tagged with
    `tag_id` unless it's None. Returns the entry id."""
    counter = iter(range(1_000_000))
    feeds: dict[str, str] = {}

    async def _make_entry(
        source: str,
        tag_id: str | None,
        hours_old: float,
        *,
        paywalled: bool = False,
        content: str | None = "Body text",
        embedding: list[float] | None = None,
    ) -> str:
        if source not in feeds:
            news_source = await insert_news_source(source, paywalled, db_session)
            feed = await insert_news_feed(
                source,
                f"https://example.com/{source}.xml",
                FeedType.RSS,
                news_source.id,
                db_session,
            )
            feeds[source] = feed.id
        external_id = f"story-ext-{next(counter)}"
        item = NewsItem(
            title="A headline",
            link=f"https://example.com/{external_id}",
            pub_date=datetime.now(UTC) - timedelta(hours=hours_old),
            external_id=external_id,
        )
        await insert_news_entries([item], feeds[source], db_session)
        [entry_id] = await select_news_entry_ids_by_external_ids(
            [external_id], db_session
        )
        if tag_id is not None:
            await set_news_entry_tag(entry_id, tag_id, db_session)
            await upsert_standalone_story_update(entry_id, tag_id, db_session)
        if content is not None:
            await set_news_entry_content(entry_id, content, db_session)
        if embedding is not None:
            await set_news_entry_embedding(entry_id, embedding, db_session)
        return entry_id

    return _make_entry


async def _group(title: str, tag_id: str, entry_ids: list[str], db) -> str:
    """Puts `entry_ids` in a shared story update, as
    `api.domains.stories.service.grouping`
    does."""
    return await insert_story_update(title, tag_id, entry_ids, db)


def _since(hours: float) -> datetime:
    return datetime.now(UTC) - timedelta(hours=hours)


async def test_select_story_entries_keys_grouped_entries_by_group(
    db_session, tag_ids, make_entry
):
    politics, _ = tag_ids
    a = await make_entry("Source A", politics, 2)
    b = await make_entry("Source B", politics, 3)
    standalone = await make_entry("Source A", politics, 4)
    group_id = await _group("A story", politics, [a, b], db_session)

    rows = await select_story_entries(_since(72), db_session)

    by_entry = {row.entry_id: row.item_id for row in rows}
    assert by_entry == {a: group_id, b: group_id, standalone: standalone}


async def test_select_story_entries_includes_older_entries_of_an_active_group(
    db_session, tag_ids, make_entry
):
    politics, _ = tag_ids
    old = await make_entry("Source A", politics, 100)
    recent = await make_entry("Source B", politics, 1)
    await _group("A story", politics, [old, recent], db_session)

    rows = await select_story_entries(_since(72), db_session)

    assert {row.entry_id for row in rows} == {old, recent}


async def test_select_story_entries_skips_stories_with_no_entry_in_the_window(
    db_session, tag_ids, make_entry
):
    politics, _ = tag_ids
    await make_entry("Source A", politics, 100)

    assert await select_story_entries(_since(72), db_session) == []


async def test_select_story_entries_skips_untagged_entries(
    db_session, tag_ids, make_entry
):
    await make_entry("Source A", None, 1)

    assert await select_story_entries(_since(72), db_session) == []


async def test_select_story_entries_reports_source_paywall_content_and_story(
    db_session, tag_ids, make_entry
):
    politics, _ = tag_ids
    paywalled = await make_entry(
        "Paywalled Source", politics, 1, paywalled=True, content=None
    )
    blank = await make_entry("Free Source", politics, 1, content="   ")
    readable = await make_entry("Free Source", politics, 1, embedding=[1.0, 0.0, 0.0])

    rows = {
        row.entry_id: row for row in await select_story_entries(_since(72), db_session)
    }

    assert rows[paywalled].is_paywalled is True
    assert rows[paywalled].has_content is False
    assert rows[blank].is_paywalled is False
    assert rows[blank].has_content is False
    assert rows[readable].has_content is True
    assert rows[readable].story_id == rows[readable].item_id
    assert rows[blank].source_id == rows[readable].source_id
    assert rows[paywalled].source_id != rows[readable].source_id
    assert {row.tag_id for row in rows.values()} == {politics}


async def test_select_story_publisher_counts_counts_distinct_sources_per_story(
    db_session, tag_ids, make_entry
):
    politics, _ = tag_ids
    a1 = await make_entry("Source A", politics, 1)
    a2 = await make_entry("Source A", politics, 2)
    b = await make_entry("Source B", politics, 3)
    await _group("A story", politics, [a1, a2, b], db_session)
    await make_entry("Source C", politics, 4)
    await make_entry("Source D", politics, 24 * 20)

    counts = await select_story_publisher_counts(_since(24 * 14), db_session)

    assert sorted(counts) == [1, 2]


async def test_replace_top_story_candidates_replaces_every_period(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Top Replace Tag")
    first = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)
    second = first + timedelta(minutes=30)
    await replace_top_story_candidates(
        {"day": [candidate_row("stale", tag)], "month": [candidate_row("stale", tag)]},
        first,
        db_session,
    )

    await replace_top_story_candidates(
        {
            "day": [candidate_row("today", tag)],
            "month": [candidate_row("today", tag), candidate_row("older", tag)],
        },
        second,
        db_session,
    )

    day = await select_top_story_candidates("day", db_session)
    month = await select_top_story_candidates("month", db_session)
    assert [r.item_id for r in day] == ["today"]
    assert [r.item_id for r in month] == ["older", "today"]
    assert await select_top_story_candidates("week", db_session) == []
    assert await select_top_candidates_computed_at(db_session) == second


async def test_select_top_candidates_computed_at_is_none_when_empty(db_session):
    await replace_top_story_candidates({}, datetime.now(UTC), db_session)

    assert await select_top_candidates_computed_at(db_session) is None


async def test_select_story_timelines_lists_updates_oldest_first(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Timeline Tag")
    a1 = await world.entry(tag, source="A", hours_old=200)
    old = await insert_story_update("Resigns", tag, [a1], db_session)
    b1 = await world.entry(tag, source="B", hours_old=2, title="Huang is back")
    new = await world.group("Returns", tag, [b1])
    await merge_stories(old, [new], db_session)
    await update_story_title(old, "Huang scandal", db_session)
    await update_story_overview(old, "Huang resigned. He is back.", 2, db_session)
    lone = await world.entry(tag, source="C", title="A lone article")

    timelines = await select_story_timelines([old, lone, "missing"], db_session)

    assert timelines[old].title == "Huang scandal"
    assert timelines[old].tldr == "Huang resigned. He is back."
    assert timelines[lone].tldr is None
    assert [(u.id, u.headline) for u in timelines[old].updates] == [
        (old, "Resigns"),
        (new, "Returns"),
    ]
    assert timelines[lone].title is None
    assert [u.headline for u in timelines[lone].updates] == ["A lone article"]
    assert "missing" not in timelines
    assert await select_story_timelines([], db_session) == {}
