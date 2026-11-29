"""Unit tests for api/platform/pubsub.py. The Redis client is mocked
throughout -- exercising a real publish means calling a real Redis
instance, which unit tests must never do (matches
tests/unit/api/domains/news/service/test_tagging.py's rationale for mocking the LLM
call)."""

from unittest.mock import AsyncMock, MagicMock, patch

import anyio


async def test_publish_top_stories_event_publishes_type_and_payload_on_its_channel():
    from api.platform.pubsub import publish_top_stories_event

    mock_client = AsyncMock()
    with patch("api.platform.pubsub.get_redis_client", return_value=mock_client):
        await publish_top_stories_event("top_stories.updated", {"update_ids": ["a"]})

    channel, message = mock_client.publish.call_args.args
    assert channel == "top-stories:events"
    assert (
        message == '{"type": "top_stories.updated", "payload": {"update_ids": ["a"]}}'
    )


async def test_publish_top_stories_event_swallows_a_redis_failure():
    from api.platform.pubsub import publish_top_stories_event

    mock_client = AsyncMock()
    mock_client.publish.side_effect = ConnectionError("redis unreachable")
    with patch("api.platform.pubsub.get_redis_client", return_value=mock_client):
        await publish_top_stories_event("top_stories.updated", {"update_ids": []})


async def test_stream_top_stories_events_formats_named_events_and_keep_alives():
    from api.platform.pubsub import stream_top_stories_events

    async def fake_stream(channel):
        assert channel == "top-stories:events"
        yield '{"type": "top_stories.updated", "payload": {"update_ids": ["a"]}}'
        yield None

    with patch("api.platform.pubsub.stream_channel", fake_stream):
        chunks = [chunk async for chunk in stream_top_stories_events()]

    assert chunks == [
        'event: top_stories.updated\ndata: {"update_ids": ["a"]}\n\n',
        ": keep-alive\n\n",
    ]


async def test_stream_top_stories_events_skips_a_malformed_message():
    from api.platform.pubsub import stream_top_stories_events

    async def fake_stream(channel):
        yield "not json"
        yield '{"payload": {}}'
        yield '["a list"]'
        yield '{"type": "top_stories.updated", "payload": {"update_ids": ["a"]}}'

    with (
        patch("api.platform.pubsub.stream_channel", fake_stream),
        patch("api.platform.pubsub.logger") as logger,
    ):
        chunks = [chunk async for chunk in stream_top_stories_events()]

    assert chunks == ['event: top_stories.updated\ndata: {"update_ids": ["a"]}\n\n']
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
    from api.platform.pubsub import stream_channel

    pubsub = _fake_pubsub([None, {"data": "hello"}])
    client = MagicMock()
    client.pubsub.return_value = pubsub
    with patch("api.platform.pubsub.get_redis_client", return_value=client):
        stream = stream_channel("story:s:events")
        first = await anext(stream)
        second = await anext(stream)
        await stream.aclose()

    pubsub.subscribe.assert_awaited_once_with("story:s:events")
    assert (first, second) == (None, "hello")
    assert pubsub.cleaned_up == ["unsubscribe:story:s:events", "aclose"]


async def test_stream_channel_cleans_up_when_the_consumer_is_cancelled():
    # Starlette's StreamingResponse cancels an anyio cancel scope when the
    # client disconnects. That cancellation is level-triggered: every await
    # inside the scope is cancelled again, including the ones in `finally`.
    from api.platform.pubsub import stream_channel

    pubsub = _fake_pubsub([])
    client = MagicMock()
    client.pubsub.return_value = pubsub
    waiting = anyio.Event()

    async def consume():
        waiting.set()
        async for _ in stream_channel("story:s:events"):
            pass

    with patch("api.platform.pubsub.get_redis_client", return_value=client):
        async with anyio.create_task_group() as task_group:
            task_group.start_soon(consume)
            await waiting.wait()
            await anyio.sleep(0.01)
            task_group.cancel_scope.cancel()

    assert pubsub.cleaned_up == ["unsubscribe:story:s:events", "aclose"]


async def test_publish_story_event_publishes_on_the_storys_channel():
    from api.platform.pubsub import publish_story_event

    mock_client = AsyncMock()
    with patch("api.platform.pubsub.get_redis_client", return_value=mock_client):
        await publish_story_event("story-1", "story.updated", {"update_ids": ["u"]})

    channel, message = mock_client.publish.call_args.args
    assert channel == "story:story-1:events"
    assert message == '{"type": "story.updated", "payload": {"update_ids": ["u"]}}'


async def test_stream_story_events_formats_events_from_the_storys_channel():
    from api.platform.pubsub import stream_story_events

    async def fake_stream(channel):
        assert channel == "story:story-1:events"
        yield '{"type": "story.updated", "payload": {"update_ids": ["u"]}}'
        yield None

    with patch("api.platform.pubsub.stream_channel", fake_stream):
        chunks = [chunk async for chunk in stream_story_events("story-1")]

    assert chunks == [
        'event: story.updated\ndata: {"update_ids": ["u"]}\n\n',
        ": keep-alive\n\n",
    ]
