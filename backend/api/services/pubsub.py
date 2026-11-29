"""Notifications over Redis pub/sub, served back out as SSE.

- `user:{id}:events` (KER-184) carries a reader's typed events, such as
  `briefing.updated`, published with `publish_user_event` and streamed by
  `GET /briefings/subscribe`.
- `top-stories:events` (KER-236) carries `top_stories.updated` when updates
  get summaries, published with `publish_top_stories_event` and streamed by
  `GET /top-stories/subscribe`. One channel for everyone: summaries and the
  candidate sets are shared, so the client just refetches.
- `story:{id}:events` (KER-233) carries a story's events, such as
  `story.updated` when its updates get summaries, published with
  `publish_story_event` and streamed by `GET /stories/{id}/subscribe`. It's
  per story, not per reader: a story's text is the same for everyone.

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


def user_events_channel(user_id: uuid.UUID | str) -> str:
    return f"user:{user_id}:events"


def story_events_channel(story_id: str) -> str:
    return f"story:{story_id}:events"


TOP_STORIES_EVENTS_CHANNEL = "top-stories:events"


async def publish_user_event(
    user_id: uuid.UUID | str, event_type: str, payload: dict
) -> None:
    await _publish(user_events_channel(user_id), event_type, payload)


async def publish_story_event(story_id: str, event_type: str, payload: dict) -> None:
    await _publish(story_events_channel(story_id), event_type, payload)


async def publish_top_stories_event(event_type: str, payload: dict) -> None:
    await _publish(TOP_STORIES_EVENTS_CHANNEL, event_type, payload)


async def _publish(channel: str, event_type: str, payload: dict) -> None:
    """Best effort: never raises. A missed message is covered by the client's
    refetch when its EventSource reconnects."""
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
    """SSE text for the reader's events channel."""
    async for text in stream_events(user_events_channel(user_id)):
        yield text


async def stream_story_events(story_id: str) -> AsyncIterator[str]:
    """SSE text for a story's events channel."""
    async for text in stream_events(story_events_channel(story_id)):
        yield text


async def stream_top_stories_events() -> AsyncIterator[str]:
    """SSE text for the shared Top stories channel."""
    async for text in stream_events(TOP_STORIES_EVENTS_CHANNEL):
        yield text


async def stream_events(channel: str) -> AsyncIterator[str]:
    """SSE text for `channel`: one named event per message, and a keep-alive
    comment when it's quiet. A malformed message is logged and skipped
    rather than ending the stream."""
    async for data in stream_channel(channel):
        if data is None:
            yield ": keep-alive\n\n"
            continue
        try:
            message = json.loads(data)
            event_type = message["type"]
            payload = json.dumps(message["payload"])
        except (ValueError, KeyError, TypeError):
            logger.warning("Skipping malformed event on %s: %r", channel, data)
            continue
        yield f"event: {event_type}\ndata: {payload}\n\n"
