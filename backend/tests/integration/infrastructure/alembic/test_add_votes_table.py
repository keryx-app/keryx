"""Integration tests for the `votes` table and the `Vote` model
(see infrastructure/alembic/versions/<rev>_add_votes_table.py and
infrastructure/models/user.py).

Runs against the real test Postgres database (see
tests/integration/conftest.py) rather than mocking the DB, consistent with
every other test in this suite. The `db_session` fixture clears `votes`
before and after each test; `users` is not cleared by the fixture, so every
test here creates a uniquely-named user and deletes it explicitly.
"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError

from api.crud.news import NewsItem, insert_news_entries, insert_news_source
from infrastructure.models.news import FeedType, NewsEntryModel
from infrastructure.models.user import User, Vote, VoteType

_DOWN_REVISION = "6152733c8130"  # the revision immediately before this migration


async def _make_user(db_session, email: str) -> uuid.UUID:
    user = User(
        email=email,
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user.id


async def _make_news_entry_id(db_session, external_id: str) -> str:
    source = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )
    await insert_news_entries(
        [
            NewsItem(
                title="A News Title",
                link=f"https://example.com/{external_id}",
                pub_date=datetime(2026, 1, 1, tzinfo=UTC),
                external_id=external_id,
            )
        ],
        source.id,
        db_session,
    )
    result = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.external_id == external_id)
    )
    return result.scalar_one()


@pytest.fixture
async def user_id(db_session):
    email = f"voter-{uuid.uuid4()}@example.com"
    uid = await _make_user(db_session, email)
    yield uid
    await db_session.execute(delete(Vote).where(Vote.user_id == uid))
    await db_session.execute(delete(User).where(User.id == uid))
    await db_session.commit()


async def test_vote_created_at_defaults_to_now(db_session, user_id):
    entry_id = await _make_news_entry_id(db_session, "vote-default-1")

    vote = Vote(user_id=user_id, news_entry_id=entry_id, vote_type=VoteType.UPVOTE)
    db_session.add(vote)
    await db_session.commit()
    await db_session.refresh(vote)

    assert isinstance(vote.created_at, datetime)
    assert vote.created_at.tzinfo is not None


async def test_vote_type_round_trips_both_values(db_session, user_id):
    entry_up = await _make_news_entry_id(db_session, "vote-up")
    entry_down = await _make_news_entry_id(db_session, "vote-down")

    db_session.add_all(
        [
            Vote(
                user_id=user_id,
                news_entry_id=entry_up,
                vote_type=VoteType.UPVOTE,
            ),
            Vote(
                user_id=user_id,
                news_entry_id=entry_down,
                vote_type=VoteType.DOWNVOTE,
            ),
        ]
    )
    await db_session.commit()

    rows = await db_session.execute(
        text("SELECT news_entry_id, vote_type FROM votes ORDER BY vote_type")
    )
    stored = dict(rows.all())
    assert stored == {entry_down: "downvote", entry_up: "upvote"}


async def test_one_vote_per_user_per_entry_is_enforced(db_session, user_id):
    entry_id = await _make_news_entry_id(db_session, "vote-unique-1")

    db_session.add(
        Vote(user_id=user_id, news_entry_id=entry_id, vote_type=VoteType.UPVOTE)
    )
    await db_session.commit()

    db_session.add(
        Vote(user_id=user_id, news_entry_id=entry_id, vote_type=VoteType.DOWNVOTE)
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_deleting_the_news_entry_cascades_to_its_votes(db_session, user_id):
    entry_id = await _make_news_entry_id(db_session, "vote-cascade-1")
    db_session.add(
        Vote(user_id=user_id, news_entry_id=entry_id, vote_type=VoteType.UPVOTE)
    )
    await db_session.commit()

    await db_session.execute(
        delete(NewsEntryModel).where(NewsEntryModel.id == entry_id)
    )
    await db_session.commit()

    remaining = await db_session.execute(
        select(Vote).where(Vote.news_entry_id == entry_id)
    )
    assert remaining.first() is None
