"""Per-user notifications over Redis pub/sub, served back out as SSE.

- `user:{id}:events` (KER-184) carries typed events, such as
  `briefing.updated`, published with `publish_user_event` and streamed by
  `GET /briefings/subscribe`.
- `user:{id}:summaries` is the older on-demand summary channel, streamed by
  `GET /summaries/subscribe`. It goes away with the on-demand summary
  (KER-183).

Publishing is best effort: a missed message is covered by the client's
refetch when its EventSource reconnects.
"""

import json
import logging
import uuid
from collections.abc import AsyncIterator
from functools import lru_cache

import anyio
import redis.asyncio as redis

from api.settings import get_pubsub_settings
from infrastructure.models.summary import SummaryStatus

logger = logging.getLogger(__name__)

_GET_MESSAGE_TIMEOUT_SECONDS = 30
"""How long a single get_message() call blocks before the stream yields a
keep-alive. Bounds how quickly the server notices a dropped connection; the
client's EventSource reconnects by itself either way."""

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
"""Response headers for the SSE routes: no caching, and no proxy buffering
(nginx and friends honour `X-Accel-Buffering`), so each event goes out as
soon as it's written."""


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


def user_events_channel(user_id: uuid.UUID | str) -> str:
    return f"user:{user_id}:events"


async def publish_user_event(
    user_id: uuid.UUID | str, event_type: str, payload: dict
) -> None:
    """Best effort, like `publish_summary_event`: never raises."""
    channel = user_events_channel(user_id)
    message = json.dumps({"type": event_type, "payload": payload})
    try:
        await get_redis_client().publish(channel, message)
    except Exception:
        logger.exception("Failed to publish %s on channel %s", event_type, channel)


async def stream_channel(channel: str) -> AsyncIterator[str | None]:
    """Yields each message's data on `channel`, or `None` whenever
    `_GET_MESSAGE_TIMEOUT_SECONDS` pass without one. Unsubscribes when the
    consumer stops, even when it stops by cancellation."""
    pubsub = get_redis_client().pubsub()
    await pubsub.subscribe(channel)
    try:
        while True:
            message = await pubsub.get_message(
                ignore_subscribe_messages=True, timeout=_GET_MESSAGE_TIMEOUT_SECONDS
            )
            yield message["data"] if message is not None else None
    finally:
        # On client disconnect Starlette cancels an anyio cancel scope, which
        # cancels every await inside it, these included. Shield them so the
        # Redis connection is always released.
        with anyio.CancelScope(shield=True):
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()


async def stream_user_events(user_id: uuid.UUID | str) -> AsyncIterator[str]:
    """SSE text for the reader's events channel: one named event per
    message, and a keep-alive comment when it's quiet. A malformed message
    is logged and skipped rather than ending the stream."""
    async for data in stream_channel(user_events_channel(user_id)):
        if data is None:
            yield ": keep-alive\n\n"
            continue
        try:
            message = json.loads(data)
            event_type = message["type"]
            payload = json.dumps(message["payload"])
        except (ValueError, KeyError, TypeError):
            logger.warning("Skipping malformed user event for %s: %r", user_id, data)
            continue
        yield f"event: {event_type}\ndata: {payload}\n\n"
