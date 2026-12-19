"""Integration tests for api/domains/chat/crud/messages.py. Real Postgres:
the count's time window, the user cascade and the story set-null only run
for real."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update

from api.domains.chat.crud.messages import (
    count_chat_messages_since,
    insert_chat_message,
)
from api.domains.chat.types import ChatMessageRecord
from api.domains.stories.crud.updates import merge_stories
from infrastructure.models.chat import ChatMessage
from tests.integration.api.story_helpers import StoryWorld


def _record(user_id, story_id, **overrides) -> ChatMessageRecord:
    return ChatMessageRecord(
        user_id=user_id,
        story_id=story_id,
        question="Why did Germany object?",
        answer="It feared supply would go elsewhere [a1].",
        cited_article_ids=["a-1"],
        dropped_citations=0,
        model="claude-haiku-5-5",
        input_tokens=5_000,
        output_tokens=120,
        cache_read_tokens=4_000,
        **overrides,
    )


async def _story(db) -> str:
    world = StoryWorld(db)
    tag = await world.tag("Chat Log Energy")
    entry = await world.entry(tag)
    return await world.group("Gas price cap", tag, [entry])


async def test_insert_logs_every_field(db_session, test_user):
    story_id = await _story(db_session)

    message_id = await insert_chat_message(_record(test_user.id, story_id), db_session)

    row = await db_session.scalar(
        select(ChatMessage).where(ChatMessage.id == message_id)
    )
    assert row.user_id == test_user.id
    assert row.story_id == story_id
    assert row.cited_article_ids == ["a-1"]
    assert (row.input_tokens, row.output_tokens, row.cache_read_tokens) == (
        5_000,
        120,
        4_000,
    )
    assert row.created_at is not None


async def test_count_includes_only_the_users_messages_since_the_cutoff(
    db_session, test_user, superuser
):
    story_id = await _story(db_session)
    yesterday_id = await insert_chat_message(
        _record(test_user.id, story_id), db_session
    )
    await insert_chat_message(_record(test_user.id, story_id), db_session)
    await insert_chat_message(_record(test_user.id, story_id), db_session)
    await insert_chat_message(_record(superuser.id, story_id), db_session)
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    await db_session.execute(
        update(ChatMessage)
        .where(ChatMessage.id == yesterday_id)
        .values(created_at=midnight - timedelta(seconds=1))
    )
    await db_session.commit()

    assert await count_chat_messages_since(test_user.id, midnight, db_session) == 2
    assert await count_chat_messages_since(superuser.id, midnight, db_session) == 1


async def test_a_merged_story_keeps_its_log_without_the_story(db_session, test_user):
    world = StoryWorld(db_session)
    tag = await world.tag("Chat Log Merge")
    first = await world.group("First", tag, [await world.entry(tag)])
    second = await world.group("Second", tag, [await world.entry(tag)])
    message_id = await insert_chat_message(_record(test_user.id, second), db_session)

    await merge_stories(first, [second], db_session)

    db_session.expire_all()
    row = await db_session.scalar(
        select(ChatMessage).where(ChatMessage.id == message_id)
    )
    assert row is not None
    assert row.story_id is None


async def test_deleting_the_user_deletes_their_log(db_session, test_user):
    story_id = await _story(db_session)
    await insert_chat_message(_record(test_user.id, story_id), db_session)

    await db_session.execute(
        delete(type(test_user)).where(type(test_user).id == test_user.id)
    )
    await db_session.commit()

    assert await db_session.scalar(select(ChatMessage.id)) is None
