"""Unit tests for api/domains/stories/service/overview.py. The crud calls,
the Claude call and pubsub are mocked; the queries are covered by
tests/integration/api/domains/stories/crud/test_overview.py."""

from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from api.domains.stories.rules.overview_rules import (
    StoryOverview,
    TitleAnswer,
    TldrAnswer,
)
from api.domains.stories.service import overview
from api.domains.stories.service.events import story_events, top_stories_events
from api.domains.stories.types import (
    OverviewContextItem,
    OverviewStateItem,
    OverviewUpdateItem,
)
from api.platform.pubsub import EventChannel

MODULE = "api.domains.stories.service.overview"
DAY = datetime(2026, 12, 1, tzinfo=UTC)


TITLE = "Jensen Huang scandal at Nvidia"
# Written well before the 24-hour cooldown, so the title is checked.
OLD = datetime.now(UTC) - timedelta(days=3)


def context(
    update_count,
    overview_update_count=None,
    tldr=None,
    title=TITLE,
    title_updated_at=OLD,
):
    return OverviewContextItem(
        story_id="s-1",
        title=title,
        title_updated_at=title_updated_at,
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
            return_value=StoryOverview(
                tldr="Background. Where it stands.", title_verdict="keep"
            )
        ),
    }
    with ExitStack() as stack:
        for name, mock in mocks.items():
            stack.enter_context(patch(f"{MODULE}.{name}", mock))
        mocks["publish"] = stack.enter_context(
            patch.object(EventChannel, "publish", autospec=True)
        )
        yield mocks


async def test_writes_a_tldr_for_a_story_with_three_updates(mocks):
    mocks["select_overview_context"].return_value = context(3, overview_update_count=2)

    assert await overview.write_story_overview("s-1", "db") is True

    prompt, output_type = mocks["generate_story_overview"].await_args.args
    assert f"Story title: {TITLE}" in prompt
    assert "Headline 0" in prompt and "Headline 2" in prompt
    assert output_type is StoryOverview
    mocks["update_story_overview"].assert_awaited_once_with(
        "s-1", "Background. Where it stands.", 3, "db", new_title=None
    )
    mocks["publish"].assert_awaited_once_with(
        story_events("s-1"), "story.updated", {"update_ids": []}
    )


async def test_records_a_two_update_story_with_a_fresh_title_without_a_call(mocks):
    # The split call titles a story at its 2nd update, in the same run.
    mocks["select_overview_context"].return_value = context(
        2, title_updated_at=datetime.now(UTC)
    )

    assert await overview.write_story_overview("s-1", "db") is False

    mocks["generate_story_overview"].assert_not_awaited()
    mocks["update_story_overview"].assert_awaited_once_with(
        "s-1", None, 2, "db", new_title=None
    )
    mocks["publish"].assert_not_awaited()


async def test_records_a_two_update_story_without_a_title_without_a_call(mocks):
    mocks["select_overview_context"].return_value = context(2, title=None)

    assert await overview.write_story_overview("s-1", "db") is False

    mocks["generate_story_overview"].assert_not_awaited()


async def test_checks_only_the_title_of_a_two_update_story(mocks):
    mocks["select_overview_context"].return_value = context(2)
    mocks["generate_story_overview"].return_value = TitleAnswer(title_verdict="keep")

    assert await overview.write_story_overview("s-1", "db") is False

    prompt, output_type = mocks["generate_story_overview"].await_args.args
    assert output_type is TitleAnswer
    assert "Check the story title" in prompt and "Write the TLDR." not in prompt
    mocks["update_story_overview"].assert_awaited_once_with(
        "s-1", None, 2, "db", new_title=None
    )


async def test_asks_only_for_the_tldr_while_the_title_cools_down(mocks):
    mocks["select_overview_context"].return_value = context(
        3, title_updated_at=datetime.now(UTC) - timedelta(hours=23)
    )
    mocks["generate_story_overview"].return_value = TldrAnswer(tldr="Background.")

    assert await overview.write_story_overview("s-1", "db") is True

    prompt, output_type = mocks["generate_story_overview"].await_args.args
    assert output_type is TldrAnswer
    assert "Check the story title" not in prompt
    mocks["update_story_overview"].assert_awaited_once_with(
        "s-1", "Background.", 3, "db", new_title=None
    )


async def test_checks_a_title_from_before_the_cooldown_existed(mocks):
    mocks["select_overview_context"].return_value = context(3, title_updated_at=None)

    await overview.write_story_overview("s-1", "db")

    assert mocks["generate_story_overview"].await_args.args[1] is StoryOverview


async def test_revises_a_title_that_no_longer_fits(mocks, caplog):
    mocks["select_overview_context"].return_value = context(
        4, overview_update_count=3, tldr="Background. Where it stands."
    )
    mocks["generate_story_overview"].return_value = StoryOverview(
        tldr="Background. Where it stands.",
        title_verdict="scope_changed",
        title="SEC probe into chipmakers",
    )

    with caplog.at_level("INFO", logger=MODULE):
        assert await overview.write_story_overview("s-1", "db") is True

    mocks["update_story_overview"].assert_awaited_once_with(
        "s-1",
        "Background. Where it stands.",
        4,
        "db",
        new_title="SEC probe into chipmakers",
    )
    mocks["publish"].assert_awaited_once_with(
        story_events("s-1"), "story.updated", {"update_ids": []}
    )
    assert (
        "Story s-1 title changed (scope_changed): "
        f"'{TITLE}' -> 'SEC probe into chipmakers'"
    ) in caplog.text


async def test_keeps_a_title_when_the_new_one_is_a_near_duplicate(mocks, caplog):
    mocks["select_overview_context"].return_value = context(
        4, overview_update_count=3, tldr="Background. Where it stands."
    )
    mocks["generate_story_overview"].return_value = StoryOverview(
        tldr="Background. Where it stands.",
        title_verdict="misleading",
        title="Jensen Huang Scandal At Nvidia",
    )

    with caplog.at_level("INFO", logger=MODULE):
        assert await overview.write_story_overview("s-1", "db") is False

    mocks["update_story_overview"].assert_awaited_once_with(
        "s-1", "Background. Where it stands.", 4, "db", new_title=None
    )
    mocks["publish"].assert_not_awaited()
    assert "Story s-1 title kept: misleading answer" in caplog.text


async def test_clears_the_tldr_when_a_story_drops_below_three_updates(mocks):
    mocks["select_overview_context"].return_value = context(
        2, overview_update_count=3, tldr="Old."
    )

    mocks["generate_story_overview"].return_value = TitleAnswer(title_verdict="keep")

    assert await overview.write_story_overview("s-1", "db") is True

    mocks["update_story_overview"].assert_awaited_once_with(
        "s-1", None, 2, "db", new_title=None
    )
    mocks["publish"].assert_awaited_once()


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
    mocks["publish"].assert_not_awaited()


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


async def test_notifies_top_stories_once_for_the_changed_stories():
    with patch.object(EventChannel, "publish", autospec=True) as publish:
        await overview.notify_overviews_changed(["a", "b"])

    publish.assert_awaited_once_with(
        top_stories_events, "top_stories.updated", {"story_ids": ["a", "b"]}
    )


async def test_writes_only_the_tldr_without_the_title_check(mocks):
    mocks["select_overview_context"].return_value = context(3)
    mocks["generate_story_overview"].return_value = TldrAnswer(tldr="Background.")

    assert await overview.write_story_overview("s-1", "db", check_title=False)

    prompt, output_type = mocks["generate_story_overview"].await_args.args
    assert output_type is TldrAnswer
    assert "Check the story title" not in prompt
    mocks["update_story_overview"].assert_awaited_once_with(
        "s-1", "Background.", 3, "db", new_title=None
    )


async def test_finds_active_stories_that_need_a_tldr():
    since = datetime(2026, 11, 24, tzinfo=UTC)
    states = [
        OverviewStateItem(story_id="a", update_count=2, overview_update_count=None),
        OverviewStateItem(story_id="b", update_count=3, overview_update_count=None),
        OverviewStateItem(story_id="c", update_count=4, overview_update_count=3),
        OverviewStateItem(story_id="d", update_count=3, overview_update_count=3),
    ]
    with (
        patch(
            f"{MODULE}.select_active_story_ids",
            AsyncMock(return_value=["a", "b", "c", "d"]),
        ) as active,
        patch(
            f"{MODULE}.select_overview_states", AsyncMock(return_value=states)
        ) as select_states,
    ):
        found = await overview.find_active_stories_needing_tldr(since, "db")

    # Two updates get no TLDR; d is already written for its count.
    assert found == ["b", "c"]
    active.assert_awaited_once_with(since, "db")
    select_states.assert_awaited_once_with(["a", "b", "c", "d"], "db")
