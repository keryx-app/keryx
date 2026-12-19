"""Integration tests for api/domains/chat/service/retention.py against real
Postgres: rows older than 90 days go, newer rows stay."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from api.domains.chat.crud.messages import insert_chat_message
from api.domains.chat.service.retention import prune_chat_messages
from api.domains.chat.types import ChatMessageRecord
from infrastructure.models.chat import ChatMessage
from tests.integration.api.story_helpers import StoryWorld

NOW = datetime(2026, 12, 19, 4, 0, tzinfo=UTC)


async def _message(db, user_id, story_id, age: timedelta) -> str:
    message_id = await insert_chat_message(
        ChatMessageRecord(
            user_id=user_id,
            story_id=story_id,
            question="Q",
            answer="A",
            cited_article_ids=[],
            dropped_citations=0,
            model="claude-haiku-5-5",
            input_tokens=0,
            output_tokens=0,
            cache_read_tokens=0,
        ),
        db,
    )
    await db.execute(
        update(ChatMessage)
        .where(ChatMessage.id == message_id)
        .values(created_at=NOW - age)
    )
    await db.commit()
    return message_id


async def test_deletes_messages_older_than_90_days_and_keeps_the_rest(
    db_session, test_user
):
    world = StoryWorld(db_session)
    tag = await world.tag("Chat Retention Energy")
    story = await world.group("Gas price cap", tag, [await world.entry(tag)])
    old = await _message(db_session, test_user.id, story, timedelta(days=91))
    borderline = await _message(
        db_session, test_user.id, story, timedelta(days=90, minutes=1)
    )
    recent = await _message(db_session, test_user.id, story, timedelta(days=89))
    today = await _message(db_session, test_user.id, story, timedelta(hours=1))

    deleted = await prune_chat_messages(db_session, now=NOW)

    assert deleted == 2
    left = set((await db_session.execute(select(ChatMessage.id))).scalars().all())
    assert left == {recent, today}
    assert old not in left and borderline not in left


async def test_does_nothing_when_no_message_is_old(db_session, test_user):
    world = StoryWorld(db_session)
    tag = await world.tag("Chat Retention Quiet")
    story = await world.group("Quiet", tag, [await world.entry(tag)])
    await _message(db_session, test_user.id, story, timedelta(days=1))

    assert await prune_chat_messages(db_session, now=NOW) == 0
