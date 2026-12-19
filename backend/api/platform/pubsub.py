"""Notifications over Redis pub/sub, served back out as SSE.

An `EventChannel` is one named Redis channel: `publish` sends an event on
it, and `stream` serves its events as SSE text. Domains declare their
channels (the story and Top stories channels live in
`api.domains.stories.service.events`); this module knows no channel names.

Publishing is best effort: a missed message is covered by the client's
refetch when its EventSource reconnects.
"""

import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from functools import lru_cache

import anyio
import redis.asyncio as redis
from starlette.responses import StreamingResponse

from api.platform.settings import get_pubsub_settings

logger = logging.getLogger(__name__)

_GET_MESSAGE_TIMEOUT_SECONDS = 30
"""How long a single get_message() call blocks before the stream yields a
keep-alive. Bounds how quickly the server notices a dropped connection; the
client's EventSource reconnects by itself either way."""

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


class EventStreamResponse(StreamingResponse):
    """A streamed `text/event-stream` response. As a route's
    `response_class`, it also files the route's documented response models
    under `text/event-stream` in the OpenAPI schema."""

    media_type = "text/event-stream"

    # `status_code` stays a named parameter: FastAPI reads its default to
    # document the route's success status.
    def __init__(self, content, status_code: int = 200, **kwargs) -> None:
        kwargs.setdefault("headers", SSE_HEADERS)
        super().__init__(content, status_code=status_code, **kwargs)


def sse_event(event_type: str, data: str) -> str:
    """One named server-sent event; `data` is a single line (JSON)."""
    return f"event: {event_type}\ndata: {data}\n\n"


"""Response headers for the SSE routes: no caching, and no proxy buffering
(nginx and friends honour `X-Accel-Buffering`), so each event goes out as
soon as it's written."""


@lru_cache
def get_redis_client() -> redis.Redis:
    settings = get_pubsub_settings()
    return redis.from_url(settings.redis_url, decode_responses=True)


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


@dataclass(frozen=True)
class EventChannel:
    """One Redis pub/sub channel, by name. Two channels with the same name
    are equal, so tests can assert which channel an event went to."""

    name: str

    async def publish(self, event_type: str, payload: dict) -> None:
        """Sends `{"type": event_type, "payload": payload}`. Best effort:
        never raises, since a missed message is covered by the client's
        refetch when its EventSource reconnects."""
        message = json.dumps({"type": event_type, "payload": payload})
        try:
            await get_redis_client().publish(self.name, message)
        except Exception:
            logger.exception(
                "Failed to publish %s on channel %s", event_type, self.name
            )

    async def stream(self) -> AsyncIterator[str]:
        """SSE text for the channel: one named event per message, and a
        keep-alive comment when it's quiet. A malformed message is logged
        and skipped rather than ending the stream."""
        async for data in stream_channel(self.name):
            if data is None:
                yield ": keep-alive\n\n"
                continue
            try:
                message = json.loads(data)
                event_type = message["type"]
                payload = json.dumps(message["payload"])
            except (ValueError, KeyError, TypeError):
                logger.warning("Skipping malformed event on %s: %r", self.name, data)
                continue
            yield sse_event(event_type, payload)
