"""Integration test for the `learn-entity-signals` job's work (KER-197):
prepare, learn per reader and prune, run against seeded opens in a real
Postgres. The Inngest wiring is unit tested in
tests/unit/api/inngest/test_functions.py."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select

from api.domains.engagement.crud.entity_signals import replace_user_entity_signals
from api.domains.engagement.crud.reader_events import insert_entry_open
from api.domains.engagement.service.entity_signals import (
    learn_entity_signals_for_user,
    prepare_entity_signal_run,
    prune_entity_signals,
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
from infrastructure.models.user import ReaderEventSource, User, UserEntitySignal

NOW = datetime.now(UTC).replace(microsecond=0)


@pytest.fixture
async def other_user_id(db_session):
    user = User(
        email=f"signals-{uuid.uuid4()}@example.com",
        hashed_password="x",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    user_id = user.id
    yield user_id
    await db_session.rollback()
    await db_session.execute(delete(User).where(User.id == user_id))
    await db_session.commit()


@pytest.fixture
def world(db_session):
    """Factory for entries: `entry(name, days_ago, entities)` persists an
    article published `days_ago` days before NOW, linked to `entities`."""
    state: dict[str, str] = {}

    async def entry(name: str, days_ago: float, entities: list[str]) -> str:
        if "feed" not in state:
            source = await insert_news_source("Signals Source", False, db_session)
            feed = await insert_news_feed(
                "Signals Feed",
                "https://example.com/signals.xml",
                FeedType.RSS,
                source.id,
                db_session,
            )
            state["feed"] = feed.id
        item = NewsItem(
            title=name,
            link=f"https://example.com/{name}",
            pub_date=NOW - timedelta(days=days_ago),
            external_id=name,
        )
        await insert_news_entries([item], state["feed"], db_session)
        [entry_id] = await select_news_entry_ids_by_external_ids([name], db_session)
        if entities:
            ids = await get_or_create_entities(entities, db_session)
            await link_entities_to_news_entry(entry_id, list(ids.values()), db_session)
        return entry_id

    return entry


async def _open(db_session, user_id, entry_id, days_ago: float) -> None:
    await insert_entry_open(
        user_id,
        entry_id,
        ReaderEventSource.FEED,
        NOW - timedelta(days=days_ago),
        db_session,
    )


async def _signal_names(db_session, user_id) -> set[str]:
    ids = await get_or_create_entities(
        ["Rare Club", "Big Story", "Everywhere", "Quick Burst"], db_session
    )
    names = {v: k for k, v in ids.items()}
    result = await db_session.execute(
        select(UserEntitySignal.entity_id).where(UserEntitySignal.user_id == user_id)
    )
    return {names[row[0]] for row in result}


async def test_the_job_learns_only_entities_that_qualify(
    db_session, test_user, other_user_id, world
):
    # Background: 40 articles published in the window, most about "Everywhere".
    for i in range(36):
        await world(f"bg-{i}", days_ago=10, entities=["Everywhere"])

    # "Rare Club": 3 standalone stories, opened 20, 12 and 2 days ago -> qualifies.
    rare = [
        await world(f"rare-{i}", days_ago=21, entities=["Rare Club", "Everywhere"])
        for i in range(3)
    ]
    for entry_id, days_ago in zip(rare, [20, 12, 2], strict=True):
        await _open(db_session, test_user.id, entry_id, days_ago)

    # "Big Story": 3 articles in ONE news group, opened over 18 days -> one story.
    category = await insert_tag_category("Signals", db_session)
    tag = await insert_tag("Signals", category.id, db_session)
    big = [
        await world(f"big-{i}", days_ago=21, entities=["Big Story"]) for i in range(3)
    ]
    await insert_story_update("Big Story", tag.id, big, db_session)
    for entry_id, days_ago in zip(big, [20, 10, 2], strict=True):
        await _open(db_session, test_user.id, entry_id, days_ago)

    # "Quick Burst": 3 stories, but all opened within 4 days -> span too short.
    quick = [
        await world(f"quick-{i}", days_ago=6, entities=["Quick Burst"])
        for i in range(3)
    ]
    for entry_id, days_ago in zip(quick, [5, 3, 1], strict=True):
        await _open(db_session, test_user.id, entry_id, days_ago)

    # An open older than 30 days doesn't count and doesn't make a reader active.
    stale = await world("stale", days_ago=40, entities=["Rare Club"])
    await _open(db_session, other_user_id, stale, 35)
    # ... and that reader's old signal is pruned.
    ids = await get_or_create_entities(["Rare Club"], db_session)
    await replace_user_entity_signals(
        other_user_id, {ids["Rare Club"]: 0.1}, NOW - timedelta(days=1), db_session
    )

    run = await prepare_entity_signal_run(NOW, db_session)
    assert run.user_ids == [test_user.id]
    for user_id in run.user_ids:
        await learn_entity_signals_for_user(user_id, run, db_session)
    await prune_entity_signals(run, db_session)

    # "Everywhere" passes the threshold (3 stories over 18 days via rare-*)
    # but its lift is below 1: 3 of 9 opens vs 39 of 45 articles in the
    # window. "Rare Club": 3 of 9 opens vs 3 of 45 articles, so lift 5.
    assert await _signal_names(db_session, test_user.id) == {"Rare Club"}
    assert await _signal_names(db_session, other_user_id) == set()


async def test_a_second_run_replaces_the_first(db_session, test_user, world):
    for i in range(20):
        await world(f"bg-{i}", days_ago=10, entities=[])
    rare = [
        await world(f"rare-{i}", days_ago=21, entities=["Rare Club"]) for i in range(3)
    ]
    for entry_id, days_ago in zip(rare, [20, 12, 2], strict=True):
        await _open(db_session, test_user.id, entry_id, days_ago)

    first = await prepare_entity_signal_run(NOW - timedelta(hours=1), db_session)
    await learn_entity_signals_for_user(test_user.id, first, db_session)
    second = await prepare_entity_signal_run(NOW, db_session)
    await learn_entity_signals_for_user(test_user.id, second, db_session)
    await prune_entity_signals(second, db_session)

    result = await db_session.execute(
        select(UserEntitySignal.computed_at).where(
            UserEntitySignal.user_id == test_user.id
        )
    )
    assert [row[0] for row in result] == [NOW]
