"""Unit tests for api/domains/stories/service/breaking.py. The crud calls and
the Claude call are mocked; the queries are covered by
tests/integration/api/domains/stories/crud/test_breaking.py."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from api.domains.stories.rules.breaking_rules import (
    BreakingDecision,
    BreakingVerdict,
)
from api.domains.stories.service import breaking
from api.domains.stories.types import BreakingCandidateItem

MODULE = "api.domains.stories.service.breaking"
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def candidate(id_):
    return BreakingCandidateItem(
        id=id_,
        story_title=None,
        headline=f"Headline {id_}",
        article_titles=[f"Title {id_}"],
        earlier_headlines=[],
    )


async def test_judges_recent_unjudged_updates_and_stores_the_verdicts():
    select = AsyncMock(return_value=[candidate("u-1"), candidate("u-2")])
    store = AsyncMock()
    decide = AsyncMock(
        return_value=BreakingDecision(
            verdicts=[BreakingVerdict(update="B2", breaking=True)]
        )
    )
    with (
        patch(f"{MODULE}.select_breaking_candidates", select),
        patch(f"{MODULE}.update_breaking_verdicts", store),
        patch(f"{MODULE}.decide_breaking", decide),
    ):
        flagged = await breaking.flag_breaking_updates(NOW, "db")

    assert flagged == 1
    select.assert_awaited_once_with(
        NOW - timedelta(hours=24), breaking.MAX_UPDATES_PER_RUN, "db"
    )
    prompt = decide.await_args.args[0]
    assert "B1: Headline u-1" in prompt and "B2: Headline u-2" in prompt
    store.assert_awaited_once_with({"u-1": False, "u-2": True}, NOW, "db")


async def test_makes_no_call_when_nothing_waits_for_a_verdict():
    decide = AsyncMock()
    with (
        patch(f"{MODULE}.select_breaking_candidates", AsyncMock(return_value=[])),
        patch(f"{MODULE}.decide_breaking", decide),
    ):
        assert await breaking.flag_breaking_updates(NOW, "db") == 0

    decide.assert_not_awaited()


async def test_sends_updates_in_batches():
    candidates = [candidate(f"u-{i}") for i in range(breaking.BATCH_SIZE + 3)]
    store = AsyncMock()
    decide = AsyncMock(return_value=BreakingDecision(verdicts=[]))
    with (
        patch(
            f"{MODULE}.select_breaking_candidates", AsyncMock(return_value=candidates)
        ),
        patch(f"{MODULE}.update_breaking_verdicts", store),
        patch(f"{MODULE}.decide_breaking", decide),
    ):
        await breaking.flag_breaking_updates(NOW, "db")

    assert decide.await_count == 2
    sizes = [len(call.args[0]) for call in store.await_args_list]
    assert sizes == [breaking.BATCH_SIZE, 3]


async def test_a_failed_call_leaves_its_batch_unjudged_and_carries_on():
    candidates = [candidate(f"u-{i}") for i in range(breaking.BATCH_SIZE + 1)]
    store = AsyncMock()
    decide = AsyncMock(
        side_effect=[
            RuntimeError("claude down"),
            BreakingDecision(verdicts=[BreakingVerdict(update="B1", breaking=True)]),
        ]
    )
    with (
        patch(
            f"{MODULE}.select_breaking_candidates", AsyncMock(return_value=candidates)
        ),
        patch(f"{MODULE}.update_breaking_verdicts", store),
        patch(f"{MODULE}.decide_breaking", decide),
    ):
        flagged = await breaking.flag_breaking_updates(NOW, "db")

    assert flagged == 1
    store.assert_awaited_once_with({f"u-{breaking.BATCH_SIZE}": True}, NOW, "db")


def test_is_actively_breaking_applies_the_24_hour_window():
    assert breaking.is_actively_breaking(True, NOW - timedelta(hours=1), NOW)
    assert not breaking.is_actively_breaking(True, NOW - timedelta(hours=25), NOW)
