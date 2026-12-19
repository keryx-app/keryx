import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.chat.types import ChatMessageRecord
from infrastructure.models.chat import ChatMessage


async def insert_chat_message(record: ChatMessageRecord, db: AsyncSession) -> str:
    """Logs one completed question and answer. Returns the row's id."""
    message = ChatMessage(**record.model_dump())
    db.add(message)
    await db.commit()
    return message.id


async def count_chat_messages_since(
    user_id: uuid.UUID, since: datetime, db: AsyncSession
) -> int:
    """How many questions `user_id` asked from `since` on."""
    return await db.scalar(
        select(func.count())
        .select_from(ChatMessage)
        .where(ChatMessage.user_id == user_id, ChatMessage.created_at >= since)
    )
