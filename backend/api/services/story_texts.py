"""Legacy: asking for story texts for the updates a set of readers' Top
stories show. Picking those updates is ranking's job
(`api.services.top_stories.find_top_story_update_ids`), so this moves to the
ranking domain in KER-256. Writing the texts lives in `api.domains.stories`.
"""

import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.service.texts import story_texts_event, updates_needing_text
from api.platform.inngest_client import get_inngest_client
from api.services.top_stories import find_top_story_update_ids

logger = logging.getLogger(__name__)


async def find_story_ids_needing_text(
    user_ids: Sequence[uuid.UUID | str], db: AsyncSession, now: datetime
) -> list[str]:
    update_ids = await find_top_story_update_ids(user_ids, db)
    return await updates_needing_text(update_ids, db, now)


async def request_story_texts(
    user_ids: Sequence[uuid.UUID | str], db: AsyncSession, now: datetime | None = None
) -> None:
    """Asks for text for the stories these readers will see. Best effort:
    a failure is logged and rolled back, and the next rebuild asks again."""
    now = now or datetime.now(UTC)
    try:
        item_ids = await find_story_ids_needing_text(user_ids, db, now)
        if item_ids:
            await get_inngest_client().send(story_texts_event(item_ids, now))
    except Exception:
        await db.rollback()
        logger.exception("Failed to request story texts for %d users", len(user_ids))
