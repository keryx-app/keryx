"""Unit tests for api.inngest.functions.generate_summary,
schedule_newsletters and deliver_newsletter. For generate_summary, the two-step body
-- everything it delegates to (generate_summary_content, select_summary_status,
publish_summary_event) is mocked, since this only tests that the function
wires its two steps together correctly, not their individual behavior
(covered by their own unit/integration tests in api.services.summaries /
api.crud.summaries / api.services.pubsub).

Inngest's ctx.step.run(step_id, fn) executes `fn` immediately in the local
dev/test harness (no real Inngest server involved) and returns its result.
`@get_inngest_client().create_function(...)` wraps the handler in an
`inngest._internal.function.Function` whose public `.call(...)` drives
Inngest's full execution/middleware machinery -- too heavy for a unit test.
`._handler` is the raw, undecorated `async def generate_summary(ctx)`
function underneath, so calling it directly with a stubbed `ctx` exercises
the same code path a real Inngest run would, without that machinery.

`api.inngest.functions` imports `api.database`, which eagerly constructs
`DatabaseSettings()` at import time (see
tests/unit/api/routers/test_inngest.py for the same rationale) -- needs
POSTGRES_USER/POSTGRES_PASSWORD set just to collect this file. Set before
any `api.inngest.functions` import, not after.
"""

import os

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6380/0")

from unittest.mock import AsyncMock, patch  # noqa: E402

from infrastructure.models.summary import SummaryStatus  # noqa: E402


class _StubStep:
    def __init__(self):
        self.sent_events: list[tuple[str, list]] = []
        self.ran: list[str] = []

    async def run(self, step_id, fn):
        self.ran.append(step_id)
        return await fn()

    async def send_event(self, step_id, events):
        self.sent_events.append((step_id, events))
        return [f"event-{i}" for i, _ in enumerate(events)]


class _StubEvent:
    def __init__(self, data):
        self.data = data


class _StubContext:
    def __init__(self, data=None):
        self.event = _StubEvent(data or {})
        self.step = _StubStep()


async def test_generate_summary_generates_then_publishes():
    from api.inngest.functions import generate_summary

    ctx = _StubContext(
        {
            "summary_id": "summary-1",
            "user_id": "user-1",
            "topics": [{"tag_id": "tag-1", "entry_ids": ["entry-1"]}],
        }
    )

    with (
        patch(
            "api.inngest.functions.generate_summary_content", AsyncMock()
        ) as mock_generate,
        patch(
            "api.inngest.functions.select_summary_status",
            AsyncMock(return_value=SummaryStatus.COMPLETED),
        ) as mock_select_status,
        patch(
            "api.inngest.functions.publish_summary_event", AsyncMock()
        ) as mock_publish,
    ):
        await generate_summary._handler(ctx)

    mock_generate.assert_awaited_once()
    generate_args = mock_generate.await_args.args
    assert generate_args[0] == "summary-1"
    assert generate_args[1] == [{"tag_id": "tag-1", "entry_ids": ["entry-1"]}]

    mock_select_status.assert_awaited_once()
    assert mock_select_status.await_args.args[0] == "summary-1"

    mock_publish.assert_awaited_once_with(
        "user-1", "summary-1", SummaryStatus.COMPLETED
    )


async def test_generate_summary_restores_the_enum_after_step_memoization():
    """Inngest memoizes step output as JSON, so a SummaryStatus (a StrEnum)
    comes back from ctx.step.run as a plain str, not the enum -- reproduced
    here by having the mocked select_summary_status return a str, the way
    the real memoized step would. publish_summary_event must still receive
    a SummaryStatus, not that raw str (regression test for the
    'str' object has no attribute 'value' crash this caused)."""
    from api.inngest.functions import generate_summary

    ctx = _StubContext(
        {
            "summary_id": "summary-1",
            "user_id": "user-1",
            "topics": [{"tag_id": "tag-1", "entry_ids": ["entry-1"]}],
        }
    )

    with (
        patch("api.inngest.functions.generate_summary_content", AsyncMock()),
        patch(
            "api.inngest.functions.select_summary_status",
            AsyncMock(return_value="completed"),
        ),
        patch(
            "api.inngest.functions.publish_summary_event", AsyncMock()
        ) as mock_publish,
    ):
        await generate_summary._handler(ctx)

    mock_publish.assert_awaited_once_with(
        "user-1", "summary-1", SummaryStatus.COMPLETED
    )


async def test_generate_summary_skips_publish_when_summary_row_is_gone():
    """An unknown summary_id (select_summary_status returns None) must not
    crash the publish step -- it just has nothing to announce."""
    from api.inngest.functions import generate_summary

    ctx = _StubContext({"summary_id": "summary-1", "user_id": "user-1", "topics": []})

    with (
        patch("api.inngest.functions.generate_summary_content", AsyncMock()),
        patch(
            "api.inngest.functions.select_summary_status", AsyncMock(return_value=None)
        ),
        patch(
            "api.inngest.functions.publish_summary_event", AsyncMock()
        ) as mock_publish,
    ):
        await generate_summary._handler(ctx)

    mock_publish.assert_not_awaited()


async def test_schedule_newsletters_requests_one_delivery_per_new_delivery():
    from api.inngest.functions import schedule_newsletters

    ctx = _StubContext()

    with patch(
        "api.inngest.functions.schedule_due_newsletters",
        AsyncMock(return_value=["delivery-1", "delivery-2"]),
    ) as mock_schedule:
        await schedule_newsletters._handler(ctx)

    mock_schedule.assert_awaited_once()
    now = mock_schedule.await_args.args[0]
    assert now.tzinfo is not None

    assert len(ctx.step.sent_events) == 1
    step_id, events = ctx.step.sent_events[0]
    assert step_id == "request-newsletter-deliveries"
    assert [(event.id, event.name, event.data) for event in events] == [
        (
            "newsletter-requested-delivery-1",
            "newsletter/requested",
            {"delivery_id": "delivery-1"},
        ),
        (
            "newsletter-requested-delivery-2",
            "newsletter/requested",
            {"delivery_id": "delivery-2"},
        ),
    ]


async def test_schedule_newsletters_sends_nothing_when_nobody_is_due():
    from api.inngest.functions import schedule_newsletters

    ctx = _StubContext()

    with patch(
        "api.inngest.functions.schedule_due_newsletters",
        AsyncMock(return_value=[]),
    ):
        await schedule_newsletters._handler(ctx)

    assert ctx.step.sent_events == []


async def test_deliver_newsletter_runs_prepare_generate_send():
    from api.inngest.functions import deliver_newsletter

    ctx = _StubContext({"delivery_id": "delivery-1"})
    prepared = {"summary_id": "summary-1", "topics": [{"tag_id": "t", "entry_ids": []}]}

    with (
        patch(
            "api.inngest.functions.prepare_newsletter",
            AsyncMock(return_value=prepared),
        ) as mock_prepare,
        patch(
            "api.inngest.functions.generate_newsletter", AsyncMock(return_value=True)
        ) as mock_generate,
        patch("api.inngest.functions.send_newsletter", AsyncMock()) as mock_send,
    ):
        await deliver_newsletter._handler(ctx)

    assert ctx.step.ran == ["prepare", "generate", "send"]
    assert mock_prepare.await_args.args[0] == "delivery-1"
    assert mock_generate.await_args.args[:3] == (
        "delivery-1",
        "summary-1",
        prepared["topics"],
    )
    assert mock_send.await_args.args[0] == "delivery-1"


async def test_deliver_newsletter_stops_when_there_is_nothing_to_send():
    from api.inngest.functions import deliver_newsletter

    ctx = _StubContext({"delivery_id": "delivery-1"})

    with (
        patch("api.inngest.functions.prepare_newsletter", AsyncMock(return_value=None)),
        patch("api.inngest.functions.generate_newsletter", AsyncMock()) as mock_gen,
        patch("api.inngest.functions.send_newsletter", AsyncMock()) as mock_send,
    ):
        await deliver_newsletter._handler(ctx)

    assert ctx.step.ran == ["prepare"]
    mock_gen.assert_not_awaited()
    mock_send.assert_not_awaited()


async def test_deliver_newsletter_stops_when_generation_did_not_produce_an_email():
    from api.inngest.functions import deliver_newsletter

    ctx = _StubContext({"delivery_id": "delivery-1"})

    with (
        patch(
            "api.inngest.functions.prepare_newsletter",
            AsyncMock(return_value={"summary_id": "summary-1", "topics": []}),
        ),
        patch(
            "api.inngest.functions.generate_newsletter", AsyncMock(return_value=False)
        ),
        patch("api.inngest.functions.send_newsletter", AsyncMock()) as mock_send,
    ):
        await deliver_newsletter._handler(ctx)

    assert ctx.step.ran == ["prepare", "generate"]
    mock_send.assert_not_awaited()


async def test_mark_newsletter_delivery_failed_records_the_final_error():
    from api.inngest.functions import mark_newsletter_delivery_failed

    ctx = _StubContext(
        {
            "event": {
                "name": "newsletter/requested",
                "data": {"delivery_id": "delivery-1"},
            },
            "error": {"name": "ResendError", "message": "Resend is down"},
        }
    )

    with patch(
        "api.inngest.functions.fail_newsletter_delivery", AsyncMock()
    ) as mock_fail:
        await mark_newsletter_delivery_failed(ctx)

    assert mock_fail.await_args.args[:2] == ("delivery-1", "Resend is down")


async def test_mark_newsletter_delivery_failed_has_a_fallback_message():
    from api.inngest.functions import mark_newsletter_delivery_failed

    ctx = _StubContext({"event": {"data": {"delivery_id": "delivery-1"}}})

    with patch(
        "api.inngest.functions.fail_newsletter_delivery", AsyncMock()
    ) as mock_fail:
        await mark_newsletter_delivery_failed(ctx)

    assert mock_fail.await_args.args[:2] == ("delivery-1", "Delivery failed")


class _AsyncSessionStub:
    async def __aenter__(self):
        return "db"

    async def __aexit__(self, *args):
        return None


def _entry_ids(count):
    return [f"entry-{i}" for i in range(count)]


async def test_extract_news_content_runs_one_step_per_chunk_of_entries():
    from api.inngest.functions import extract_news_content

    ids = _entry_ids(23)
    ctx = _StubContext({"entry_ids": ids})
    entries = [type("E", (), {"id": i, "url": f"https://x/{i}"})() for i in ids]

    with (
        patch("api.inngest.functions.SessionLocal", _AsyncSessionStub),
        patch(
            "api.inngest.functions.select_news_entries_by_ids",
            AsyncMock(return_value=entries),
        ),
        patch(
            "api.inngest.functions.extract_content_for_entry", AsyncMock()
        ) as mock_extract,
        patch("api.inngest.functions.get_inngest_client") as mock_client,
    ):
        mock_client.return_value.send = AsyncMock()
        await extract_news_content._handler(ctx)

    assert ctx.step.ran == [
        "load-entries",
        "extract-chunk-0",
        "extract-chunk-1",
        "extract-chunk-2",
        "send-content-extracted-event",
    ]
    assert sorted(call.args[0] for call in mock_extract.await_args_list) == sorted(ids)


async def test_group_news_entries_runs_one_step_per_chunk_in_order():
    from api.inngest.functions import group_news_entries

    ids = _entry_ids(12)
    ctx = _StubContext({"entry_ids": ids})

    with (
        patch("api.inngest.functions.SessionLocal", _AsyncSessionStub),
        patch("api.inngest.functions.group_news_entry", AsyncMock()) as mock_group,
        patch("api.inngest.functions.get_inngest_client") as mock_client,
    ):
        mock_client.return_value.send = AsyncMock()
        await group_news_entries._handler(ctx)

    assert ctx.step.ran == ["group-chunk-0", "group-chunk-1", "send-grouped-event"]
    assert [call.args[0] for call in mock_group.await_args_list] == ids


async def test_group_news_entries_retries_a_failing_entry_without_failing_the_step():
    from api.inngest.functions import group_news_entries

    ctx = _StubContext({"entry_ids": ["entry-0", "entry-1"]})

    async def group(entry_id, db):
        if entry_id == "entry-0":
            raise RuntimeError("voyage down")

    with (
        patch("api.inngest.functions.SessionLocal", _AsyncSessionStub),
        patch(
            "api.inngest.functions.group_news_entry", AsyncMock(side_effect=group)
        ) as mock_group,
        patch("api.inngest.functions.asyncio.sleep", AsyncMock()),
        patch("api.inngest.functions.get_inngest_client") as mock_client,
    ):
        mock_client.return_value.send = AsyncMock()
        await group_news_entries._handler(ctx)

    calls = [call.args[0] for call in mock_group.await_args_list]
    assert calls.count("entry-0") == 3
    assert calls.count("entry-1") == 1
    assert ctx.step.ran[-1] == "send-grouped-event"


async def test_group_news_entries_fails_the_step_when_every_entry_fails():
    import pytest

    from api.inngest.functions import group_news_entries

    ctx = _StubContext({"entry_ids": ["entry-0", "entry-1"]})

    with (
        patch("api.inngest.functions.SessionLocal", _AsyncSessionStub),
        patch(
            "api.inngest.functions.group_news_entry",
            AsyncMock(side_effect=RuntimeError("voyage down")),
        ),
        patch("api.inngest.functions.asyncio.sleep", AsyncMock()),
        patch("api.inngest.functions.get_inngest_client") as mock_client,
    ):
        mock_client.return_value.send = AsyncMock()
        with pytest.raises(RuntimeError, match="Every entry"):
            await group_news_entries._handler(ctx)

    mock_client.return_value.send.assert_not_awaited()
