"""Integration tests for `api/domains/engagement/crud/reader_events.py` against a real
Postgres
instance -- the once-a-day rule lives in a unique expression index that only
a real database enforces. See `tests/integration/api/conftest.py` for the
persisted `test_user` and `superuser` fixtures.
"""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from api.domains.engagement.crud.reader_events import (
    count_opened_entries_since,
    insert_entry_open,
    insert_story_expand,
    select_entity_open_stats,
    select_user_ids_with_opens_since,
)
from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.entry_entities import link_entities_to_news_entry
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.stories.crud.updates import insert_story_update
from api.domains.taxonomy.crud.entities import get_or_create_entities
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import FeedType
from infrastructure.models.user import (
    ReaderEvent,
    ReaderEventKind,
    ReaderEventSource,
)


@pytest.fixture
async def entry_id(db_session) -> str:
    news_source = await insert_news_source("Test Source", False, db_session)
    feed = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    item = NewsItem(
        title="A News Title",
        link="https://example.com/a",
        pub_date=datetime(2024, 1, 1, tzinfo=UTC),
        external_id="ext-1",
    )
    await insert_news_entries([item], feed.id, db_session)
    [created_id] = await select_news_entry_ids_by_external_ids(["ext-1"], db_session)
    return created_id


async def _events(db_session, user_id) -> list[ReaderEvent]:
    result = await db_session.execute(
        select(ReaderEvent)
        .where(ReaderEvent.user_id == user_id)
        .order_by(ReaderEvent.occurred_at)
    )
    return list(result.scalars().all())


MORNING = datetime(2026, 11, 23, 9, 0, tzinfo=UTC)


async def test_insert_entry_open_records_the_open(db_session, test_user, entry_id):
    await insert_entry_open(
        test_user.id, entry_id, ReaderEventSource.FEED, MORNING, db_session
    )

    [event] = await _events(db_session, test_user.id)
    assert event.kind == ReaderEventKind.OPEN
    assert event.source == ReaderEventSource.FEED
    assert event.entry_id == entry_id
    assert event.story_update_id is None
    assert event.occurred_at == MORNING


async def test_a_repeat_open_on_the_same_utc_day_keeps_the_first(
    db_session, test_user, entry_id
):
    await insert_entry_open(
        test_user.id, entry_id, ReaderEventSource.FEED, MORNING, db_session
    )
    await insert_entry_open(
        test_user.id,
        entry_id,
        ReaderEventSource.BOOKMARKS,
        MORNING + timedelta(hours=10),
        db_session,
    )

    [event] = await _events(db_session, test_user.id)
    assert event.source == ReaderEventSource.FEED
    assert event.occurred_at == MORNING


async def test_an_open_on_the_next_utc_day_is_recorded(db_session, test_user, entry_id):
    late = datetime(2026, 11, 22, 23, 30, tzinfo=UTC)
    early_next_day = datetime(2026, 11, 23, 0, 30, tzinfo=UTC)

    await insert_entry_open(
        test_user.id, entry_id, ReaderEventSource.FEED, late, db_session
    )
    await insert_entry_open(
        test_user.id, entry_id, ReaderEventSource.FEED, early_next_day, db_session
    )

    events = await _events(db_session, test_user.id)
    assert [event.occurred_at for event in events] == [late, early_next_day]


async def test_the_day_boundary_is_utc_not_the_callers_offset(
    db_session, test_user, entry_id
):
    # 01:00 at +02:00 is 23:00 UTC on the 22nd: the same UTC day as 10:00 UTC
    # on the 22nd, so the second open is a repeat.
    athens = timezone(timedelta(hours=2))
    await insert_entry_open(
        test_user.id,
        entry_id,
        ReaderEventSource.FEED,
        datetime(2026, 11, 22, 10, 0, tzinfo=UTC),
        db_session,
    )
    await insert_entry_open(
        test_user.id,
        entry_id,
        ReaderEventSource.FEED,
        datetime(2026, 11, 23, 1, 0, tzinfo=athens),
        db_session,
    )

    events = await _events(db_session, test_user.id)
    assert len(events) == 1
    assert events[0].occurred_at.astimezone(UTC).date() == date(2026, 11, 22)


async def test_insert_story_expand_records_the_expand(db_session, test_user):
    await insert_story_expand(
        test_user.id, "story-1", ReaderEventSource.BRIEFING, MORNING, db_session
    )

    [event] = await _events(db_session, test_user.id)
    assert event.kind == ReaderEventKind.EXPAND
    assert event.source == ReaderEventSource.BRIEFING
    assert event.story_update_id == "story-1"
    assert event.entry_id is None


async def test_a_repeat_expand_on_the_same_utc_day_keeps_the_first(
    db_session, test_user
):
    await insert_story_expand(
        test_user.id, "story-1", ReaderEventSource.BRIEFING, MORNING, db_session
    )
    await insert_story_expand(
        test_user.id,
        "story-1",
        ReaderEventSource.FEED,
        MORNING + timedelta(hours=1),
        db_session,
    )

    [event] = await _events(db_session, test_user.id)
    assert event.source == ReaderEventSource.BRIEFING


async def test_an_open_and_an_expand_of_the_same_id_are_both_kept(
    db_session, test_user, entry_id
):
    # A standalone entry's id is also its story key.
    await insert_entry_open(
        test_user.id, entry_id, ReaderEventSource.FEED, MORNING, db_session
    )
    await insert_story_expand(
        test_user.id, entry_id, ReaderEventSource.FEED, MORNING, db_session
    )

    events = await _events(db_session, test_user.id)
    assert {event.kind for event in events} == {
        ReaderEventKind.OPEN,
        ReaderEventKind.EXPAND,
    }


async def test_another_users_open_does_not_block_yours(
    db_session, test_user, superuser, entry_id
):
    await insert_entry_open(
        superuser.id, entry_id, ReaderEventSource.FEED, MORNING, db_session
    )
    await insert_entry_open(
        test_user.id, entry_id, ReaderEventSource.FEED, MORNING, db_session
    )

    assert len(await _events(db_session, test_user.id)) == 1


async def test_a_naive_occurred_at_is_rejected(db_session, test_user, entry_id):
    with pytest.raises(ValueError):
        await insert_entry_open(
            test_user.id,
            entry_id,
            ReaderEventSource.FEED,
            datetime(2026, 11, 23, 9, 0),
            db_session,
        )


# --- KER-197 reads ----------------------------------------------------------

WINDOW_START = datetime(2026, 11, 1, tzinfo=UTC)
RUN_AT = WINDOW_START + timedelta(days=30)


@pytest.fixture
def make_entry(db_session):
    """Factory: persists an entry published at `published`, linked to the
    given entity names. Returns its id."""
    state: dict[str, str] = {}

    async def _make_entry(
        external_id: str, published: datetime, entities: list[str]
    ) -> str:
        if "feed_id" not in state:
            source = await insert_news_source("Stats Source", False, db_session)
            feed = await insert_news_feed(
                "Stats Feed",
                "https://example.com/stats.xml",
                FeedType.RSS,
                source.id,
                db_session,
            )
            state["feed_id"] = feed.id
        item = NewsItem(
            title=external_id,
            link=f"https://example.com/{external_id}",
            pub_date=published,
            external_id=external_id,
        )
        await insert_news_entries([item], state["feed_id"], db_session)
        [entry_id] = await select_news_entry_ids_by_external_ids(
            [external_id], db_session
        )
        if entities:
            ids = await get_or_create_entities(entities, db_session)
            await link_entities_to_news_entry(entry_id, list(ids.values()), db_session)
        return entry_id

    return _make_entry


async def _open(db_session, user_id, entry_id, when: datetime) -> None:
    await insert_entry_open(user_id, entry_id, ReaderEventSource.FEED, when, db_session)


async def test_user_ids_with_opens_since_skip_older_opens_and_expands(
    db_session, test_user, superuser, make_entry
):
    entry = await make_entry("e-1", WINDOW_START, [])
    await _open(db_session, test_user.id, entry, WINDOW_START + timedelta(days=1))
    await _open(db_session, superuser.id, entry, WINDOW_START - timedelta(days=1))
    await insert_story_expand(
        superuser.id,
        entry,
        ReaderEventSource.FEED,
        WINDOW_START + timedelta(days=1),
        db_session,
    )

    assert await select_user_ids_with_opens_since(WINDOW_START, db_session) == [
        test_user.id
    ]


async def test_count_opened_entries_counts_each_article_once(
    db_session, test_user, make_entry
):
    a = await make_entry("e-a", WINDOW_START, [])
    b = await make_entry("e-b", WINDOW_START, [])
    old = await make_entry("e-old", WINDOW_START, [])
    await _open(db_session, test_user.id, a, WINDOW_START + timedelta(days=1))
    await _open(db_session, test_user.id, a, WINDOW_START + timedelta(days=2))
    await _open(db_session, test_user.id, b, WINDOW_START + timedelta(days=1))
    await _open(db_session, test_user.id, old, WINDOW_START - timedelta(hours=1))

    assert await count_opened_entries_since(test_user.id, WINDOW_START, db_session) == 2


async def test_entity_open_stats_count_opens_stories_span_and_published(
    db_session, test_user, make_entry
):
    """Two grouped entries count as one story; a standalone entry is its own
    story. `published_entries` counts every article in the window that
    mentions the entity, opened or not, and ignores older ones and ones
    dated at or after the run time."""
    category = await insert_tag_category("Stats", db_session)
    tag = await insert_tag("Stats", category.id, db_session)
    g1 = await make_entry("g-1", WINDOW_START, ["NATO"])
    g2 = await make_entry("g-2", WINDOW_START, ["NATO"])
    await insert_story_update("NATO summit", tag.id, [g1, g2], db_session)
    solo = await make_entry("solo", WINDOW_START + timedelta(days=3), ["NATO", "EU"])
    await make_entry("unopened", WINDOW_START + timedelta(days=4), ["NATO"])
    await make_entry("too-old", WINDOW_START - timedelta(days=1), ["NATO"])
    await make_entry("at-run-time", RUN_AT, ["NATO"])
    await make_entry("future", RUN_AT + timedelta(days=1), ["NATO"])

    first = WINDOW_START + timedelta(days=1)
    last = WINDOW_START + timedelta(days=16)
    await _open(db_session, test_user.id, g1, first)
    await _open(db_session, test_user.id, g2, first + timedelta(hours=1))
    await _open(db_session, test_user.id, solo, last)

    stats = await select_entity_open_stats(
        test_user.id, WINDOW_START, RUN_AT, db_session
    )

    by_name = {row.entity_id: row for row in stats}
    ids = await get_or_create_entities(["NATO", "EU"], db_session)
    nato = by_name[ids["NATO"]]
    assert nato.opened_entries == 3
    assert nato.stories == 2
    assert nato.first_opened_at == first
    assert nato.last_opened_at == last
    assert nato.published_entries == 4  # g-1, g-2, solo, unopened
    eu = by_name[ids["EU"]]
    assert (eu.opened_entries, eu.stories, eu.published_entries) == (1, 1, 1)
    assert [row.entity_id for row in stats] == sorted(by_name)


async def test_entity_open_stats_are_empty_without_opens(db_session, test_user):
    assert (
        await select_entity_open_stats(test_user.id, WINDOW_START, RUN_AT, db_session)
        == []
    )
