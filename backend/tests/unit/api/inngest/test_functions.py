"""Unit tests for api.inngest.functions: schedule_newsletters,
deliver_newsletter and the ingestion pipeline functions. Everything they
delegate to is mocked, since these only test that each function wires its
steps together correctly, not the individual behavior (covered by their own
tests).

Inngest's ctx.step.run(step_id, fn) executes `fn` immediately in the local
dev/test harness (no real Inngest server involved) and returns its result.
`@get_inngest_client().create_function(...)` wraps the handler in an
`inngest._internal.function.Function` whose public `.call(...)` drives
Inngest's full execution/middleware machinery -- too heavy for a unit test.
`._handler` is the raw, undecorated `async def <function>(ctx)`
function underneath, so calling it directly with a stubbed `ctx` exercises
the same code path a real Inngest run would, without that machinery.

`api.inngest.functions` imports `api.platform.database`, which eagerly constructs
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


async def test_schedule_newsletters_requests_one_delivery_per_new_delivery():
    from api.inngest.functions.newsletters import schedule_newsletters

    ctx = _StubContext()

    with patch(
        "api.inngest.functions.newsletters.schedule_due_newsletters",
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
    from api.inngest.functions.newsletters import schedule_newsletters

    ctx = _StubContext()

    with patch(
        "api.inngest.functions.newsletters.schedule_due_newsletters",
        AsyncMock(return_value=[]),
    ):
        await schedule_newsletters._handler(ctx)

    assert ctx.step.sent_events == []


async def test_deliver_newsletter_runs_prepare_generate_send():
    from api.inngest.functions.newsletters import deliver_newsletter

    ctx = _StubContext({"delivery_id": "delivery-1"})
    prepared = {"summary_id": "summary-1", "topics": [{"tag_id": "t", "entry_ids": []}]}

    with (
        patch(
            "api.inngest.functions.newsletters.prepare_newsletter",
            AsyncMock(return_value=prepared),
        ) as mock_prepare,
        patch(
            "api.inngest.functions.newsletters.generate_newsletter",
            AsyncMock(return_value=True),
        ) as mock_generate,
        patch(
            "api.inngest.functions.newsletters.send_newsletter", AsyncMock()
        ) as mock_send,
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
    from api.inngest.functions.newsletters import deliver_newsletter

    ctx = _StubContext({"delivery_id": "delivery-1"})

    with (
        patch(
            "api.inngest.functions.newsletters.prepare_newsletter",
            AsyncMock(return_value=None),
        ),
        patch(
            "api.inngest.functions.newsletters.generate_newsletter", AsyncMock()
        ) as mock_gen,
        patch(
            "api.inngest.functions.newsletters.send_newsletter", AsyncMock()
        ) as mock_send,
    ):
        await deliver_newsletter._handler(ctx)

    assert ctx.step.ran == ["prepare"]
    mock_gen.assert_not_awaited()
    mock_send.assert_not_awaited()


async def test_deliver_newsletter_stops_when_generation_did_not_produce_an_email():
    from api.inngest.functions.newsletters import deliver_newsletter

    ctx = _StubContext({"delivery_id": "delivery-1"})

    with (
        patch(
            "api.inngest.functions.newsletters.prepare_newsletter",
            AsyncMock(return_value={"summary_id": "summary-1", "topics": []}),
        ),
        patch(
            "api.inngest.functions.newsletters.generate_newsletter",
            AsyncMock(return_value=False),
        ),
        patch(
            "api.inngest.functions.newsletters.send_newsletter", AsyncMock()
        ) as mock_send,
    ):
        await deliver_newsletter._handler(ctx)

    assert ctx.step.ran == ["prepare", "generate"]
    mock_send.assert_not_awaited()


async def test_mark_newsletter_delivery_failed_records_the_final_error():
    from api.inngest.functions.newsletters import mark_newsletter_delivery_failed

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
        "api.inngest.functions.newsletters.fail_newsletter_delivery", AsyncMock()
    ) as mock_fail:
        await mark_newsletter_delivery_failed(ctx)

    assert mock_fail.await_args.args[:2] == ("delivery-1", "Resend is down")


async def test_mark_newsletter_delivery_failed_has_a_fallback_message():
    from api.inngest.functions.newsletters import mark_newsletter_delivery_failed

    ctx = _StubContext({"event": {"data": {"delivery_id": "delivery-1"}}})

    with patch(
        "api.inngest.functions.newsletters.fail_newsletter_delivery", AsyncMock()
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


def _pipeline_patches(
    entry_ids,
    group=None,
    user_ids=("user-1", "user-2"),
    extract=None,
    stories=None,
    assign=None,
    overviews=None,
):
    """Patches every service `process_ingested_entries` delegates to and
    returns them by name, so each test overrides only the one it cares
    about."""
    entries = [type("E", (), {"id": i, "url": f"https://x/{i}"})() for i in entry_ids]
    return {
        "get_news_entries": AsyncMock(return_value=entries),
        "extract_content_for_entry": extract or AsyncMock(),
        "classify_and_tag_news_entries": AsyncMock(),
        "group_news_entry": group or AsyncMock(),
        "load_candidate_pool": AsyncMock(return_value="pool"),
        "find_stories_to_assign": AsyncMock(return_value=stories or {}),
        "assign_story_updates": assign or AsyncMock(),
        "find_stories_needing_overview": AsyncMock(return_value=overviews or []),
        "flag_breaking_updates": AsyncMock(return_value=0),
        "compute_top_story_candidates": AsyncMock(return_value=0),
        "list_active_user_ids": AsyncMock(return_value=list(user_ids)),
        "refresh_feed_cache_for_user": AsyncMock(),
        "request_story_texts": AsyncMock(),
        "asyncio.sleep": AsyncMock(),
    }


async def _run_pipeline(ctx, mocks, write_overview=None, notify=None):
    from contextlib import ExitStack

    from api.inngest.functions.ingestion import process_ingested_entries

    with ExitStack() as stack:
        for name, mock in mocks.items():
            stack.enter_context(patch(f"api.inngest.functions.ingestion.{name}", mock))
        stack.enter_context(
            patch("api.inngest.functions.steps.SessionLocal", _AsyncSessionStub)
        )
        stack.enter_context(
            patch(
                "api.inngest.functions.steps.write_story_overview",
                write_overview or AsyncMock(return_value=False),
            )
        )
        stack.enter_context(
            patch(
                "api.inngest.functions.steps.notify_overviews_changed",
                notify or AsyncMock(),
            )
        )
        stack.enter_context(
            patch("api.inngest.functions.steps.asyncio.sleep", AsyncMock())
        )
        await process_ingested_entries._handler(ctx)


async def test_process_ingested_entries_runs_every_stage_in_one_run():
    ids = _entry_ids(23)
    ctx = _StubContext({"entry_ids": ids})
    mocks = _pipeline_patches(ids)

    await _run_pipeline(ctx, mocks)

    assert ctx.step.ran == [
        "load-entries",
        "extract-chunk-0",
        "extract-chunk-1",
        "extract-chunk-2",
        "classify-and-tag",
        "group-chunk-0",
        "group-chunk-1",
        "group-chunk-2",
        "find-stories-to-assign",
        "find-stories-needing-overview",
        "flag-breaking-updates",
        "compute-top-story-candidates",
        "load-active-user-ids",
        "refresh-user-1",
        "refresh-user-2",
        "request-story-texts",
    ]
    extracted = [
        call.args[0] for call in mocks["extract_content_for_entry"].await_args_list
    ]
    assert sorted(extracted) == sorted(ids)
    assert mocks["classify_and_tag_news_entries"].await_args.args[0] == ids
    grouped = [call.args[0] for call in mocks["group_news_entry"].await_args_list]
    assert grouped == ids
    # One shared candidate pool per grouping step, passed to every entry.
    assert mocks["load_candidate_pool"].await_count == 3
    pools = {call.kwargs["pool"] for call in mocks["group_news_entry"].await_args_list}
    assert pools == {"pool"}
    assert mocks["request_story_texts"].await_args.args[0] == ["user-1", "user-2"]


async def test_process_ingested_entries_retries_a_failing_entry_in_its_step():
    async def group(entry_id, db, pool):
        if entry_id == "entry-0":
            raise RuntimeError("voyage down")

    ctx = _StubContext({"entry_ids": ["entry-0", "entry-1"]})
    mocks = _pipeline_patches(
        ["entry-0", "entry-1"], group=AsyncMock(side_effect=group)
    )

    await _run_pipeline(ctx, mocks)

    calls = [call.args[0] for call in mocks["group_news_entry"].await_args_list]
    assert calls.count("entry-0") == 3
    assert calls.count("entry-1") == 1
    assert ctx.step.ran[-2:] == ["refresh-user-2", "request-story-texts"]


async def test_process_ingested_entries_fails_the_step_when_every_entry_fails():
    import pytest

    ctx = _StubContext({"entry_ids": ["entry-0", "entry-1"]})
    mocks = _pipeline_patches(
        ["entry-0", "entry-1"],
        extract=AsyncMock(side_effect=RuntimeError("network down")),
    )

    with pytest.raises(RuntimeError, match="Every entry"):
        await _run_pipeline(ctx, mocks)

    assert ctx.step.ran == ["load-entries", "extract-chunk-0"]
    mocks["classify_and_tag_news_entries"].assert_not_awaited()


async def test_process_ingested_entries_refreshes_feeds_when_top_candidates_fail():
    ctx = _StubContext({"entry_ids": ["entry-0"]})
    mocks = _pipeline_patches(["entry-0"])
    mocks["compute_top_story_candidates"] = AsyncMock(side_effect=RuntimeError("boom"))

    await _run_pipeline(ctx, mocks)

    mocks["compute_top_story_candidates"].assert_awaited_once()
    assert ctx.step.ran[-4:] == [
        "load-active-user-ids",
        "refresh-user-1",
        "refresh-user-2",
        "request-story-texts",
    ]
    assert mocks["refresh_feed_cache_for_user"].await_count == 2


async def test_process_ingested_entries_rebuilds_only_recently_active_users():
    from datetime import UTC, datetime, timedelta

    ctx = _StubContext({"entry_ids": ["entry-0"]})
    mocks = _pipeline_patches(["entry-0"], user_ids=("user-1",))

    before = datetime.now(UTC)
    await _run_pipeline(ctx, mocks)
    after = datetime.now(UTC)

    since = mocks["list_active_user_ids"].await_args.args[0]
    assert before - timedelta(days=14) <= since <= after - timedelta(days=14)
    mocks["compute_top_story_candidates"].assert_awaited_once()
    refreshed = mocks["refresh_feed_cache_for_user"].await_args_list
    assert [c.args[0] for c in refreshed] == ["user-1"]


async def test_refresh_user_feed_cache_on_login_refreshes_without_debounce():
    from api.inngest.functions.feed_cache import refresh_user_feed_cache_on_login

    assert refresh_user_feed_cache_on_login._opts.debounce is None
    ctx = _StubContext({"user_id": "user-1"})
    with (
        patch("api.inngest.functions.feed_cache.SessionLocal", _AsyncSessionStub),
        patch(
            "api.inngest.functions.feed_cache.refresh_feed_cache_for_user", AsyncMock()
        ) as refresh,
        patch(
            "api.inngest.functions.feed_cache.request_story_texts", AsyncMock()
        ) as request,
    ):
        await refresh_user_feed_cache_on_login._handler(ctx)

    refresh.assert_awaited_once_with("user-1", "db")
    request.assert_awaited_once_with(["user-1"], "db")


async def test_generate_story_texts_writes_in_chunks_of_ten_then_notifies():
    from api.inngest.functions.story_texts import generate_story_texts

    ids = [f"story-{i}" for i in range(23)]
    ctx = _StubContext({"item_ids": ids, "key": "k"})
    write = AsyncMock(side_effect=lambda chunk, db: chunk[:1])
    with (
        patch("api.inngest.functions.steps.SessionLocal", _AsyncSessionStub),
        patch("api.inngest.functions.story_texts.write_story_texts", write),
        patch(
            "api.inngest.functions.story_texts.notify_story_texts_ready", AsyncMock()
        ) as notify,
    ):
        await generate_story_texts._handler(ctx)

    assert ctx.step.ran == [
        "write-chunk-0",
        "write-chunk-1",
        "write-chunk-2",
        "notify-readers",
    ]
    assert [len(call.args[0]) for call in write.await_args_list] == [10, 10, 3]
    notify.assert_awaited_once_with(["story-0", "story-10", "story-20"], "db")


async def test_generate_story_texts_skips_notify_when_nothing_was_written():
    from api.inngest.functions.story_texts import generate_story_texts

    ctx = _StubContext({"item_ids": ["a"], "key": "k"})
    with (
        patch("api.inngest.functions.steps.SessionLocal", _AsyncSessionStub),
        patch(
            "api.inngest.functions.story_texts.write_story_texts",
            AsyncMock(return_value=[]),
        ),
        patch(
            "api.inngest.functions.story_texts.notify_story_texts_ready", AsyncMock()
        ) as notify,
    ):
        await generate_story_texts._handler(ctx)

    assert ctx.step.ran == ["write-chunk-0"]
    notify.assert_not_awaited()


def test_generate_story_texts_is_idempotent_on_the_event_key_and_runs_one_at_a_time():
    from api.inngest.functions.story_texts import generate_story_texts

    opts = generate_story_texts._opts
    assert opts.idempotency == "event.data.key"
    assert [c.limit for c in opts.concurrency] == [1]


def test_learn_entity_signals_runs_one_at_a_time():
    from api.inngest.functions.entity_signals import learn_entity_signals

    assert [c.limit for c in learn_entity_signals._opts.concurrency] == [1]


def _signal_run(user_count):
    from api.domains.engagement.service.entity_signals import EntitySignalRun

    return EntitySignalRun(
        computed_at="2026-11-25T03:00:00Z",
        since="2026-10-26T03:00:00Z",
        total_articles=1000,
        user_ids=[f"00000000-0000-0000-0000-{i:012d}" for i in range(user_count)],
    )


async def _run_learn_entity_signals(run, learn=None):
    from api.inngest.functions.entity_signals import learn_entity_signals

    ctx = _StubContext()
    learn = learn or AsyncMock(return_value=1)
    prune = AsyncMock(return_value=0)
    with (
        patch("api.inngest.functions.steps.SessionLocal", _AsyncSessionStub),
        patch(
            "api.inngest.functions.entity_signals.prepare_entity_signal_run",
            AsyncMock(return_value=run),
        ),
        patch(
            "api.inngest.functions.entity_signals.learn_entity_signals_for_user", learn
        ),
        patch("api.inngest.functions.entity_signals.prune_entity_signals", prune),
        patch("api.inngest.functions.steps.asyncio.sleep", AsyncMock()),
    ):
        await learn_entity_signals._handler(ctx)
    return ctx, learn, prune


async def test_learn_entity_signals_learns_in_chunks_then_prunes():
    run = _signal_run(30)

    ctx, learn, prune = await _run_learn_entity_signals(run)

    assert ctx.step.ran == [
        "prepare-run",
        "learn-chunk-0",
        "learn-chunk-1",
        "prune-stale-signals",
    ]
    assert [c.args[0] for c in learn.await_args_list] == run.user_ids
    assert all(c.args[1] == run for c in learn.await_args_list)
    assert prune.await_args.args[0] == run


async def test_learn_entity_signals_still_prunes_with_no_readers():
    ctx, learn, prune = await _run_learn_entity_signals(_signal_run(0))

    assert ctx.step.ran == ["prepare-run", "prune-stale-signals"]
    learn.assert_not_awaited()
    prune.assert_awaited_once()


async def test_learn_entity_signals_skips_a_failing_reader():
    run = _signal_run(2)
    learn = AsyncMock(side_effect=[RuntimeError("boom")] * 3 + [1])

    ctx, learn, prune = await _run_learn_entity_signals(run, learn)

    assert learn.await_count == 4  # 3 attempts for the first, 1 for the second
    prune.assert_awaited_once()


async def test_learn_entity_signals_fails_the_step_when_every_reader_fails():
    import pytest

    run = _signal_run(1)
    learn = AsyncMock(side_effect=RuntimeError("db down"))

    with pytest.raises(RuntimeError, match="Every entry in this step failed"):
        await _run_learn_entity_signals(run, learn)


def test_learn_entity_signals_runs_daily():
    from api.inngest.functions.entity_signals import learn_entity_signals

    assert [t.cron for t in learn_entity_signals._triggers] == ["0 3 * * *"]


async def test_process_ingested_entries_splits_touched_stories_into_updates():
    stories = {f"story-{i}": [f"entry-{i}"] for i in range(12)}

    async def assign(story_id, new_entry_ids, db):
        if story_id == "story-0":
            raise RuntimeError("claude down")

    ctx = _StubContext({"entry_ids": ["entry-0"]})
    mocks = _pipeline_patches(
        ["entry-0"], stories=stories, assign=AsyncMock(side_effect=assign)
    )

    await _run_pipeline(ctx, mocks)

    assert "assign-updates-chunk-0" in ctx.step.ran
    assert "assign-updates-chunk-1" in ctx.step.ran
    calls = [call.args for call in mocks["assign_story_updates"].await_args_list]
    assert ("story-5", ["entry-5"]) in [(c[0], c[1]) for c in calls]
    assert [c[0] for c in calls].count("story-0") == 3
    # A story that keeps failing never stops the rest of the run.
    assert ctx.step.ran[-1] == "request-story-texts"


async def test_a_failure_to_find_stories_to_split_never_stops_the_run():
    ctx = _StubContext({"entry_ids": ["entry-0"]})
    mocks = _pipeline_patches(["entry-0"])
    mocks["find_stories_to_assign"] = AsyncMock(side_effect=RuntimeError("db"))

    await _run_pipeline(ctx, mocks)

    assert not any(step.startswith("assign-updates") for step in ctx.step.ran)
    assert ctx.step.ran[-1] == "request-story-texts"


async def test_process_ingested_entries_flags_breaking_updates_after_assignment():
    ctx = _StubContext({"entry_ids": ["entry-0"]})
    mocks = _pipeline_patches(["entry-0"], stories={"story-0": ["entry-0"]})

    await _run_pipeline(ctx, mocks)

    steps = ctx.step.ran
    assert steps.index("assign-updates-chunk-0") < steps.index("flag-breaking-updates")
    assert steps.index("flag-breaking-updates") < steps.index(
        "compute-top-story-candidates"
    )
    mocks["flag_breaking_updates"].assert_awaited_once()
    assert mocks["flag_breaking_updates"].await_args.args[1] == "db"


async def test_a_failure_to_flag_breaking_updates_never_stops_the_run():
    ctx = _StubContext({"entry_ids": ["entry-0"]})
    mocks = _pipeline_patches(["entry-0"])
    mocks["flag_breaking_updates"] = AsyncMock(side_effect=RuntimeError("db"))

    await _run_pipeline(ctx, mocks)

    assert "flag-breaking-updates" in ctx.step.ran
    assert ctx.step.ran[-1] == "request-story-texts"


async def test_process_ingested_entries_writes_overviews_before_breaking():
    overviews = [f"story-{i}" for i in range(12)]

    async def write(story_id, db):
        if story_id == "story-0":
            raise RuntimeError("claude down")
        return True

    write_overview = AsyncMock(side_effect=write)
    ctx = _StubContext({"entry_ids": ["entry-0"]})
    mocks = _pipeline_patches(
        ["entry-0"], stories={"story-0": ["entry-0"]}, overviews=overviews
    )

    notify = AsyncMock()

    await _run_pipeline(ctx, mocks, write_overview, notify)

    steps = ctx.step.ran
    assert mocks["find_stories_needing_overview"].await_args.args[0] == ["entry-0"]
    assert steps.index("assign-updates-chunk-0") < steps.index(
        "find-stories-needing-overview"
    )
    assert steps.index("write-story-overviews-0") < steps.index(
        "write-story-overviews-1"
    )
    assert steps.index("write-story-overviews-1") < steps.index("flag-breaking-updates")
    written = [call.args[0] for call in write_overview.await_args_list]
    assert sorted(set(written)) == sorted(overviews)
    # A story whose call keeps failing is retried, then skipped.
    assert written.count("story-0") == 3
    # One Top stories event for every story that changed, before breaking.
    assert steps.count("notify-top-stories") == 1
    assert steps.index("write-story-overviews-1") < steps.index("notify-top-stories")
    assert steps.index("notify-top-stories") < steps.index("flag-breaking-updates")
    notify.assert_awaited_once_with(overviews[1:])
    assert steps[-1] == "request-story-texts"


async def test_unchanged_overviews_send_no_top_stories_event():
    ctx = _StubContext({"entry_ids": ["entry-0"]})
    mocks = _pipeline_patches(
        ["entry-0"], stories={"story-0": ["entry-0"]}, overviews=["story-0"]
    )
    notify = AsyncMock()

    await _run_pipeline(ctx, mocks, AsyncMock(return_value=False), notify)

    assert "write-story-overviews-0" in ctx.step.ran
    assert "notify-top-stories" not in ctx.step.ran
    notify.assert_not_awaited()


async def test_a_failure_to_find_stories_needing_overview_never_stops_the_run():
    ctx = _StubContext({"entry_ids": ["entry-0"]})
    mocks = _pipeline_patches(["entry-0"])
    mocks["find_stories_needing_overview"] = AsyncMock(side_effect=RuntimeError("db"))

    await _run_pipeline(ctx, mocks)

    assert not any(step.startswith("write-story-overviews") for step in ctx.step.ran)
    assert ctx.step.ran[-1] == "request-story-texts"


async def test_resplit_recent_stories_replays_stories_in_small_steps():
    from api.inngest.functions.resplit import resplit_recent_stories

    story_ids = [f"story-{i}" for i in range(7)]

    async def resplit(story_id, db):
        if story_id == "story-1":
            raise RuntimeError("claude down")
        return 2

    ctx = _StubContext()
    resplit_mock = AsyncMock(side_effect=resplit)
    with (
        patch(
            "api.inngest.functions.resplit.find_stories_to_resplit",
            AsyncMock(return_value=story_ids),
        ),
        patch("api.inngest.functions.resplit.resplit_story", resplit_mock),
        patch(
            "api.inngest.functions.resplit.stories_needing_overview",
            AsyncMock(return_value=["story-0", "story-2"]),
        ) as needing_mock,
        patch("api.inngest.functions.steps.SessionLocal", _AsyncSessionStub),
        patch(
            "api.inngest.functions.steps.write_story_overview",
            AsyncMock(return_value=True),
        ) as overview_mock,
        patch(
            "api.inngest.functions.steps.notify_overviews_changed", AsyncMock()
        ) as notify_mock,
        patch("api.inngest.functions.steps.asyncio.sleep", AsyncMock()),
    ):
        result = await resplit_recent_stories._handler(ctx)

    assert ctx.step.ran == [
        "find-stories-to-resplit",
        "resplit-chunk-0",
        "resplit-chunk-1",
        "find-stories-needing-overview",
        "write-story-overviews-0",
        "notify-top-stories",
    ]
    notify_mock.assert_awaited_once_with(["story-0", "story-2"])
    # One overview per re-split story, at the end.
    assert needing_mock.await_args.args[0] == story_ids
    assert [c.args[0] for c in overview_mock.await_args_list] == [
        "story-0",
        "story-2",
    ]
    # Six stories succeed with 2 updates each; the failing one is retried
    # and skipped without failing its step.
    assert result == {"stories": 7, "updates_created": 12}
    calls = [call.args[0] for call in resplit_mock.await_args_list]
    assert calls.count("story-1") == 3


async def test_prune_chat_messages_prunes_in_one_step_daily():
    from api.inngest.functions.chat_retention import prune_chat_messages

    ctx = _StubContext()
    prune = AsyncMock(return_value=4)
    with (
        patch("api.inngest.functions.steps.SessionLocal", _AsyncSessionStub),
        patch("api.inngest.functions.chat_retention.prune", prune),
    ):
        assert await prune_chat_messages._handler(ctx) == 4

    assert ctx.step.ran == ["prune-chat-messages"]
    prune.assert_awaited_once()
    assert [c.limit for c in prune_chat_messages._opts.concurrency] == [1]
    assert prune_chat_messages._triggers[0].cron == "0 4 * * *"
