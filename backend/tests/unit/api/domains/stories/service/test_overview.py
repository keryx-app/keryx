"""Unit tests for api/domains/stories/service/overview.py. The crud calls,
the Claude call and pubsub are mocked; the queries are covered by
tests/integration/api/domains/stories/crud/test_overview.py."""

from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from api.domains.stories.rules.overview_rules import StoryOverview
from api.domains.stories.service import overview
from api.domains.stories.types import (
    OverviewContextItem,
    OverviewStateItem,
    OverviewUpdateItem,
)

MODULE = "api.domains.stories.service.overview"
DAY = datetime(2026, 12, 1, tzinfo=UTC)


def context(update_count, overview_update_count=None, tldr=None):
    return OverviewContextItem(
        story_id="s-1",
        title="Nvidia boardroom fight",
        tldr=tldr,
        overview_update_count=overview_update_count,
        updates=[
            OverviewUpdateItem(
                headline=f"Headline {i}",
                first_entry_at=DAY + timedelta(days=i),
                article_titles=[],
            )
            for i in range(update_count)
        ],
    )


@pytest.fixture
def mocks():
    mocks = {
        "select_overview_context": AsyncMock(),
        "update_story_overview": AsyncMock(),
        "generate_story_overview": AsyncMock(
            return_value=StoryOverview(tldr="Background. Where it stands.")
        ),
        "publish_story_event": AsyncMock(),
    }
    with ExitStack() as stack:
        for name, mock in mocks.items():
            stack.enter_context(patch(f"{MODULE}.{name}", mock))
        yield mocks


async def test_writes_a_tldr_for_a_story_with_three_updates(mocks):
    mocks["select_overview_context"].return_value = context(3, overview_update_count=2)

    assert await overview.write_story_overview("s-1", "db") is True

    prompt = mocks["generate_story_overview"].await_args.args[0]
    assert "Story title: Nvidia boardroom fight" in prompt
    assert "Headline 0" in prompt and "Headline 2" in prompt
    mocks["update_story_overview"].assert_awaited_once_with(
        "s-1", "Background. Where it stands.", 3, "db"
    )
    mocks["publish_story_event"].assert_awaited_once_with(
        "s-1", "story.updated", {"update_ids": []}
    )


async def test_records_a_two_update_story_without_a_call(mocks):
    mocks["select_overview_context"].return_value = context(2)

    assert await overview.write_story_overview("s-1", "db") is False

    mocks["generate_story_overview"].assert_not_awaited()
    mocks["update_story_overview"].assert_awaited_once_with("s-1", None, 2, "db")
    mocks["publish_story_event"].assert_not_awaited()


async def test_clears_the_tldr_when_a_story_drops_below_three_updates(mocks):
    mocks["select_overview_context"].return_value = context(
        2, overview_update_count=3, tldr="Old."
    )

    assert await overview.write_story_overview("s-1", "db") is True

    mocks["update_story_overview"].assert_awaited_once_with("s-1", None, 2, "db")
    mocks["publish_story_event"].assert_awaited_once()


@pytest.mark.parametrize(
    "found", [None, context(3, overview_update_count=3), context(1)]
)
async def test_skips_a_story_that_no_longer_needs_an_overview(mocks, found):
    mocks["select_overview_context"].return_value = found

    assert await overview.write_story_overview("s-1", "db") is False

    mocks["generate_story_overview"].assert_not_awaited()
    mocks["update_story_overview"].assert_not_awaited()


async def test_an_unchanged_tldr_publishes_nothing(mocks):
    mocks["select_overview_context"].return_value = context(
        4, overview_update_count=3, tldr="Background. Where it stands."
    )

    assert await overview.write_story_overview("s-1", "db") is False

    mocks["update_story_overview"].assert_awaited_once()
    mocks["publish_story_event"].assert_not_awaited()


async def test_a_failed_call_stores_nothing(mocks):
    mocks["select_overview_context"].return_value = context(3)
    mocks["generate_story_overview"].side_effect = RuntimeError("claude down")

    with pytest.raises(RuntimeError):
        await overview.write_story_overview("s-1", "db")

    mocks["update_story_overview"].assert_not_awaited()


async def test_finds_the_touched_stories_that_need_an_overview():
    states = [
        OverviewStateItem(story_id="a", update_count=1, overview_update_count=None),
        OverviewStateItem(story_id="b", update_count=3, overview_update_count=2),
        OverviewStateItem(story_id="c", update_count=3, overview_update_count=3),
    ]
    with (
        patch(
            f"{MODULE}.select_story_ids_of_entries",
            AsyncMock(return_value=["a", "b", "c"]),
        ) as story_ids,
        patch(
            f"{MODULE}.select_overview_states", AsyncMock(return_value=states)
        ) as select_states,
    ):
        found = await overview.find_stories_needing_overview(["e-1"], "db")

    assert found == ["b"]
    story_ids.assert_awaited_once_with(["e-1"], "db")
    select_states.assert_awaited_once_with(["a", "b", "c"], "db")
