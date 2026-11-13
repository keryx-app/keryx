"""Unit tests for api/services/pubsub.py. The Redis client is mocked
throughout -- exercising a real publish means calling a real Redis
instance, which unit tests must never do (matches
tests/unit/api/services/test_tagging.py's rationale for mocking the LLM
call)."""

from unittest.mock import AsyncMock, patch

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
