"""Publishes summary generation-completion notifications to Redis, and
serves them back out over SSE via GET /summaries/subscribe
(api.routers.summaries.api) -- both live in this one service now, so there
is no cross-service protocol to keep in sync.
"""

import json
import logging
from functools import lru_cache

import redis.asyncio as redis

from api.settings import get_pubsub_settings
from infrastructure.models.summary import SummaryStatus

logger = logging.getLogger(__name__)


@lru_cache
def get_redis_client() -> redis.Redis:
    settings = get_pubsub_settings()
    return redis.from_url(settings.redis_url, decode_responses=True)


async def publish_summary_event(
    user_id: str, summary_id: str, status: SummaryStatus
) -> None:
    """Best-effort: a publish failure must never fail the Inngest step this
    runs in (see api.inngest.functions.generate_summary) -- a missed
    message is caught by the frontend's reconnect-triggered refetch
    instead."""
    channel = f"user:{user_id}:summaries"
    payload = json.dumps({"summary_id": summary_id, "status": status.value})
    try:
        await get_redis_client().publish(channel, payload)
    except Exception:
        logger.exception(
            "Failed to publish summary event for summary %s on channel %s",
            summary_id,
            channel,
        )
