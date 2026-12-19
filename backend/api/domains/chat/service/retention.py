"""How long story chat questions and answers are kept (KER-306).

The log exists only to check answer quality, so rows go after
`CHAT_LOG_RETENTION`. The daily `prune-chat-messages` Inngest cron calls
`prune_chat_messages`.
"""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.chat.crud.messages import delete_chat_messages_before

logger = logging.getLogger(__name__)

CHAT_LOG_RETENTION = timedelta(days=90)


async def prune_chat_messages(db: AsyncSession, *, now: datetime | None = None) -> int:
    """Deletes logged questions older than `CHAT_LOG_RETENTION`. Returns how
    many went."""
    cutoff = (now or datetime.now(UTC)) - CHAT_LOG_RETENTION
    deleted = await delete_chat_messages_before(cutoff, db)
    logger.info("Pruned %d story chat messages from before %s", deleted, cutoff)
    return deleted
