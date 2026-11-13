"""Unit tests for api/services/pubsub.py. The Redis client is mocked
throughout -- exercising a real publish means calling a real Redis
instance, which unit tests must never do (matches
tests/unit/api/services/test_tagging.py's rationale for mocking the LLM
call)."""

from unittest.mock import AsyncMock, MagicMock, patch

import anyio

from api.services.pubsub import publish_summary_event
from infrastructure.models.summary import SummaryStatus


async def test_publish_summary_event_publishes_to_the_users_channel():
    mock_client = AsyncMock()
    with patch("api.services.pubsub.get_redis_client", return_value=mock_client):
        await publish_summary_event("user-1", "summary-1", SummaryStatus.COMPLETED)

    mock_client.publish.assert_awaited_once()
    channel, payload = mock_client.publish.call_args.args
    assert channel == "user:user-1:summaries"
    assert payload == '{"summary_id": "summary-1", "status": "completed"}'


async def test_publish_summary_event_swallows_a_redis_failure():
    mock_client = AsyncMock()
    mock_client.publish.side_effect = ConnectionError("redis unreachable")
    with patch("api.services.pubsub.get_redis_client", return_value=mock_client):
        # Must not raise -- a failed publish is a degraded UX (the
        # frontend's reconnect-triggered refetch covers it), never a
        # reason to fail the Inngest step this runs in.
        await publish_summary_event("user-1", "summary-1", SummaryStatus.FAILED)


async def test_publish_user_event_publishes_type_and_payload_on_the_events_channel():
    from api.services.pubsub import publish_user_event

    mock_client = AsyncMock()
    with patch("api.services.pubsub.get_redis_client", return_value=mock_client):
        await publish_user_event("user-1", "briefing.updated", {"item_ids": ["a"]})

    channel, message = mock_client.publish.call_args.args
    assert channel == "user:user-1:events"
    assert message == '{"type": "briefing.updated", "payload": {"item_ids": ["a"]}}'


async def test_publish_user_event_swallows_a_redis_failure():
    from api.services.pubsub import publish_user_event

    mock_client = AsyncMock()
    mock_client.publish.side_effect = ConnectionError("redis unreachable")
    with patch("api.services.pubsub.get_redis_client", return_value=mock_client):
        await publish_user_event("user-1", "briefing.updated", {"item_ids": []})


async def test_stream_user_events_formats_named_events_and_keep_alives():
    from api.services.pubsub import stream_user_events

    async def fake_stream(channel):
        assert channel == "user:user-1:events"
        yield '{"type": "briefing.updated", "payload": {"item_ids": ["a"]}}'
        yield None

    with patch("api.services.pubsub.stream_channel", fake_stream):
        chunks = [chunk async for chunk in stream_user_events("user-1")]

    assert chunks == [
        'event: briefing.updated\ndata: {"item_ids": ["a"]}\n\n',
        ": keep-alive\n\n",
    ]


async def test_stream_user_events_skips_a_malformed_message():
    from api.services.pubsub import stream_user_events

    async def fake_stream(channel):
        yield "not json"
        yield '{"payload": {}}'
        yield '["a list"]'
        yield '{"type": "briefing.updated", "payload": {"item_ids": ["a"]}}'

    with (
        patch("api.services.pubsub.stream_channel", fake_stream),
        patch("api.services.pubsub.logger") as logger,
    ):
        chunks = [chunk async for chunk in stream_user_events("user-1")]

    assert chunks == ['event: briefing.updated\ndata: {"item_ids": ["a"]}\n\n']
    assert logger.warning.call_count == 3


def _fake_pubsub(messages: list[dict | None]) -> MagicMock:
    """A redis PubSub double: `get_message` returns `messages` in turn, then
    blocks until cancelled. `unsubscribe` and `aclose` hit a checkpoint
    before recording their call, so they'd be cancelled too if the
    cleanup weren't shielded."""
    pubsub = MagicMock()
    pubsub.subscribe = AsyncMock()
    queue = list(messages)
    cleaned_up: list[str] = []

    async def get_message(**kwargs):
        if queue:
            return queue.pop(0)
        await anyio.sleep_forever()
        return None

    async def unsubscribe(channel):
        await anyio.sleep(0)
        cleaned_up.append(f"unsubscribe:{channel}")

    async def aclose():
        await anyio.sleep(0)
        cleaned_up.append("aclose")

    pubsub.get_message = get_message
    pubsub.unsubscribe = unsubscribe
    pubsub.aclose = aclose
    pubsub.cleaned_up = cleaned_up
    return pubsub


async def test_stream_channel_yields_data_and_none_on_timeout():
    from api.services.pubsub import stream_channel

    pubsub = _fake_pubsub([None, {"data": "hello"}])
    client = MagicMock()
    client.pubsub.return_value = pubsub
    with patch("api.services.pubsub.get_redis_client", return_value=client):
        stream = stream_channel("user:u:events")
        first = await anext(stream)
        second = await anext(stream)
        await stream.aclose()

    pubsub.subscribe.assert_awaited_once_with("user:u:events")
    assert (first, second) == (None, "hello")
    assert pubsub.cleaned_up == ["unsubscribe:user:u:events", "aclose"]


async def test_stream_channel_cleans_up_when_the_consumer_is_cancelled():
    # Starlette's StreamingResponse cancels an anyio cancel scope when the
    # client disconnects. That cancellation is level-triggered: every await
    # inside the scope is cancelled again, including the ones in `finally`.
    from api.services.pubsub import stream_channel

    pubsub = _fake_pubsub([])
    client = MagicMock()
    client.pubsub.return_value = pubsub
    waiting = anyio.Event()

    async def consume():
        waiting.set()
        async for _ in stream_channel("user:u:events"):
            pass

    with patch("api.services.pubsub.get_redis_client", return_value=client):
        async with anyio.create_task_group() as task_group:
            task_group.start_soon(consume)
            await waiting.wait()
            await anyio.sleep(0.01)
            task_group.cancel_scope.cancel()

    assert pubsub.cleaned_up == ["unsubscribe:user:u:events", "aclose"]
