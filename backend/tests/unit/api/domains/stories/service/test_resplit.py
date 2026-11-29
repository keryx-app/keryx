"""Unit tests for the re-split backfill (api/domains/stories/service/resplit.py).
Data access, the assignment and the Claude call are mocked."""

from contextlib import ExitStack
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from api.domains.stories.rules.update_rules import AssignmentPlan, CreatedUpdate
from api.domains.stories.service.resplit import (
    MAX_ARTICLES_PER_CALL,
    replay_batches,
    resplit_story,
)
from api.domains.stories.types import LatestStoryUpdateItem, StoryEntryDateItem

_DB = "db-session"


def entry(id_, day, hour=12):
    return StoryEntryDateItem(id=id_, date=datetime(2026, 11, day, hour, tzinfo=UTC))


def test_the_first_day_is_the_seed_and_each_later_day_is_a_batch():
    entries = [
        entry("a", 20, 1),
        entry("b", 20, 23),
        entry("c", 21),
        entry("d", 23, 2),
        entry("e", 23, 9),
    ]

    assert replay_batches(entries) == [["c"], ["d", "e"]]


def test_a_busy_day_is_split_into_capped_batches():
    busy = [entry(f"x{i:02d}", 21) for i in range(MAX_ARTICLES_PER_CALL + 2)]

    batches = replay_batches([entry("seed", 20), *busy])

    assert [len(batch) for batch in batches] == [MAX_ARTICLES_PER_CALL, 2]


def test_a_story_from_a_single_day_has_nothing_to_replay():
    assert replay_batches([entry("a", 20), entry("b", 20)]) == []
    assert replay_batches([]) == []


def _mocks(entries, plans, titles):
    return {
        "select_latest_story_update": AsyncMock(
            return_value=LatestStoryUpdateItem(
                id="original", headline="Old headline", article_count=len(entries)
            )
        ),
        "select_story_entry_dates": AsyncMock(return_value=entries),
        "assign_story_updates": AsyncMock(side_effect=plans),
        "select_story_update_article_titles": AsyncMock(return_value=titles),
        "generate_group_title": AsyncMock(return_value="Huang resigns"),
        "update_story_update_headline": AsyncMock(),
    }


async def _run(mocks):
    with ExitStack() as stack:
        for name, mock in mocks.items():
            stack.enter_context(
                patch(f"api.domains.stories.service.resplit.{name}", mock)
            )
        return await resplit_story("story-1", _DB)


def _created(n):
    return AssignmentPlan(
        creates=[CreatedUpdate(headline="H", entry_ids=["x"], tag_id="t")] * n
    )


async def test_replays_each_batch_hiding_the_later_ones():
    entries = [entry("a", 20), entry("b", 21), entry("c", 22), entry("d", 22)]
    mocks = _mocks(entries, [_created(1), AssignmentPlan()], ["T1", "T2"])

    created = await _run(mocks)

    assert created == 1
    calls = mocks["assign_story_updates"].await_args_list
    assert [call.args[:2] for call in calls] == [
        ("story-1", ["b"]),
        ("story-1", ["c", "d"]),
    ]
    assert calls[0].kwargs == {"ignore_entry_ids": ["c", "d"]}
    assert calls[1].kwargs == {"ignore_entry_ids": []}
    mocks["generate_group_title"].assert_awaited_once_with(["T1", "T2"])
    mocks["update_story_update_headline"].assert_awaited_once_with(
        "original", "Huang resigns", _DB
    )


async def test_a_single_kept_article_becomes_the_original_updates_headline():
    mocks = _mocks([entry("a", 20), entry("b", 21)], [_created(1)], ["Only title"])

    await _run(mocks)

    mocks["generate_group_title"].assert_not_awaited()
    mocks["update_story_update_headline"].assert_awaited_once_with(
        "original", "Only title", _DB
    )


async def test_leaves_the_headline_when_nothing_was_split():
    mocks = _mocks([entry("a", 20), entry("b", 21)], [AssignmentPlan()], ["T"])

    assert await _run(mocks) == 0

    mocks["update_story_update_headline"].assert_not_awaited()
