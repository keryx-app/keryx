"""Story chat limits (KER-303): at most `chat_daily_messages` questions per
reader per UTC day, and at most `chat_max_turns` questions in one
conversation.

Only completed answers are logged in `chat_messages`, so a question that
failed doesn't count. The conversation is held by the client, so its length
comes in with each request.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.chat.crud.messages import count_chat_messages_since
from api.domains.chat.rules.limits import (
    chat_day_start,
    next_chat_day_start,
    questions_left_today,
)
from api.domains.chat.service.errors import ChatConversationTooLong, ChatLimitReached
from api.platform.settings import get_chat_settings


async def check_chat_allowance(
    user_id: uuid.UUID,
    questions_in_conversation: int,
    db: AsyncSession,
    *,
    now: datetime | None = None,
) -> int:
    """Checks that `user_id` may ask one more question, the
    `questions_in_conversation`-th of its conversation (the new one
    included). Returns how many questions they'll have left today once this
    one is answered.

    Raises `ChatConversationTooLong` or `ChatLimitReached`."""
    settings = get_chat_settings()
    if questions_in_conversation > settings.chat_max_turns:
        raise ChatConversationTooLong(settings.chat_max_turns)
    now = now or datetime.now(UTC)
    asked = await count_chat_messages_since(user_id, chat_day_start(now), db)
    left = questions_left_today(asked, settings.chat_daily_messages)
    if left == 0:
        raise ChatLimitReached(settings.chat_daily_messages, next_chat_day_start(now))
    return left - 1
