"""Integration tests for the `summary_topics` / `summary_topic_entries`
tables and the `SummaryTopic` model (see
infrastructure/alembic/versions/00b946e6357a_add_summary_topics_table.py and
infrastructure/models/summary.py).

Runs against the real test Postgres database (see
tests/integration/conftest.py). `summaries` is not cleared by the shared
`db_session` fixture, so every test here deletes its own rows; `tags` /
`news_entries` / `news_feeds` / `tag_categories` *are* cleared by that
fixture, so each test creates the tag/entry data it needs.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select, text
from sqlalchemy.orm import selectinload

from api.domains.news.crud.entries import insert_news_entries
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import FeedType, NewsEntryModel
from infrastructure.models.summary import Summary, SummaryTopic, summary_topic_entries
from infrastructure.models.user import User

_DOWN_REVISION = "48e92000b1c2"  # the revision immediately before this migration


@pytest.fixture
async def user_id(db_session):
    user = User(
        email=f"summary-owner-{uuid.uuid4()}@example.com",
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    created_user_id = user.id
    yield created_user_id
    await db_session.execute(delete(Summary).where(Summary.user_id == created_user_id))
    await db_session.execute(delete(User).where(User.id == created_user_id))
    await db_session.commit()


@pytest.fixture
async def summary_id(db_session, user_id) -> str:
    now = datetime(2026, 9, 20, 12, 0, tzinfo=UTC)
    summary = Summary(
        user_id=user_id, window_start=now - timedelta(hours=12), window_end=now
    )
    db_session.add(summary)
    await db_session.commit()
    await db_session.refresh(summary)
    return summary.id


@pytest.fixture
async def tag_id(db_session) -> str:
    category = await insert_tag_category("Motorsport", db_session)
    tag = await insert_tag("Formula 1", category.id, db_session)
    return tag.id


@pytest.fixture
async def entry_id(db_session) -> str:
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="Norris takes pole",
                link="https://example.com/norris-pole",
                pub_date=datetime(2026, 9, 20, 10, 0, tzinfo=UTC),
                external_id="ext-norris-pole",
            )
        ],
        source.id,
        db_session,
    )
    result = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.external_id == "ext-norris-pole")
    )
    return result.scalar_one()


async def test_summary_topic_stores_its_text_position_and_tag(
    db_session, summary_id, tag_id
):
    topic = SummaryTopic(
        summary_id=summary_id,
        position=0,
        tag_id=tag_id,
        text="Norris took pole at Zandvoort ahead of Russell.",
    )
    db_session.add(topic)
    await db_session.commit()
    await db_session.refresh(topic)

    assert topic.id is not None
    assert topic.position == 0
    assert topic.tag_id == tag_id
    assert topic.text == "Norris took pole at Zandvoort ahead of Russell."


async def test_summary_topics_relationship_is_ordered_by_position(
    db_session, summary_id, tag_id
):
    db_session.add_all(
        [
            SummaryTopic(
                summary_id=summary_id, position=1, tag_id=tag_id, text="Second"
            ),
            SummaryTopic(
                summary_id=summary_id, position=0, tag_id=tag_id, text="First"
            ),
        ]
    )
    await db_session.commit()

    result = await db_session.execute(
        select(Summary)
        .options(selectinload(Summary.topics))
        .where(Summary.id == summary_id)
    )
    summary = result.scalar_one()

    assert [topic.text for topic in summary.topics] == ["First", "Second"]


async def test_summary_topic_entries_links_articles_to_the_topic(
    db_session, summary_id, tag_id, entry_id
):
    topic = SummaryTopic(
        summary_id=summary_id, position=0, tag_id=tag_id, text="Some paragraph"
    )
    db_session.add(topic)
    await db_session.commit()
    await db_session.refresh(topic)

    await db_session.execute(
        summary_topic_entries.insert().values(
            summary_topic_id=topic.id, news_entry_id=entry_id
        )
    )
    await db_session.commit()

    result = await db_session.execute(
        select(SummaryTopic)
        .options(selectinload(SummaryTopic.entries))
        .where(SummaryTopic.id == topic.id)
    )
    reloaded = result.scalar_one()

    assert [entry.id for entry in reloaded.entries] == [entry_id]


async def test_deleting_the_summary_cascades_to_its_topics(
    db_session, summary_id, tag_id
):
    topic = SummaryTopic(
        summary_id=summary_id, position=0, tag_id=tag_id, text="Some paragraph"
    )
    db_session.add(topic)
    await db_session.commit()
    topic_id = topic.id

    await db_session.execute(delete(Summary).where(Summary.id == summary_id))
    await db_session.commit()

    remaining = await db_session.execute(
        select(SummaryTopic).where(SummaryTopic.id == topic_id)
    )
    assert remaining.first() is None


def _alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _regclass(db_session, name: str):
    result = await db_session.execute(text("SELECT to_regclass(:name)"), {"name": name})
    return result.scalar()


async def test_migration_drops_and_recreates_both_tables(
    db_session, summary_id, tag_id
):
    """Downgrading past this migration removes `summary_topics` and
    `summary_topic_entries`; upgrading back re-adds both.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left without these tables, which
    breaks every later test until `alembic upgrade head` is re-run.
    """
    config = _alembic_config()
    # The `summary_id` fixture's db_session.refresh() left this session's
    # transaction open with a shared lock on `summaries` -- DROP TABLE
    # summary_topics (run by the synchronous alembic command below, on its
    # own connection) needs to lock `summaries` too, since
    # `summary_topics.summary_id` has a foreign key to it, and would
    # otherwise block forever waiting for this same test's own session to
    # close it, which only happens once the test function returns. Roll
    # back first to release it -- same pattern as the summaries-table
    # migration test.
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    try:
        assert await _regclass(db_session, "summary_topics") is None
        assert await _regclass(db_session, "summary_topic_entries") is None

        command.upgrade(config, "head")
        await db_session.rollback()
        assert await _regclass(db_session, "summary_topics") is not None
        assert await _regclass(db_session, "summary_topic_entries") is not None
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
