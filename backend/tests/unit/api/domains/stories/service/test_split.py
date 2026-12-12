"""Unit tests for splitting oversized stories
(api/domains/stories/service/split.py). Data access and Claude are mocked."""

import re
from datetime import UTC, datetime
from unittest.mock import AsyncMock, call, patch

import pytest

from api.domains.stories.rules.match_rules import MatchDecision
from api.domains.stories.service.split import (
    SplitPlan,
    apply_story_split,
    describe_plan,
    plan_story_split,
)
from api.domains.stories.types import SplitUpdateItem

_DB = "db-session"
_NVIDIA = [1.0, 0.0]
_FED = [0.0, 1.0]


def upd(id_, embedding, day=1) -> SplitUpdateItem:
    return SplitUpdateItem(
        id=id_,
        tag_id=f"tag-{id_}",
        headline=f"Headline {id_}",
        first_entry_at=datetime(2026, 12, day, tzinfo=UTC),
        article_titles=[f"Article {id_}"],
        embeddings=[embedding] if embedding else [],
    )


def answer_by_topic(prompt: str) -> MatchDecision:
    """Confirms the candidate whose first update shares the new update's
    topic word (nvidia/fed), like a sensible Claude would."""
    topic = re.search(r"Headline (\w+)-", prompt.split("\n")[1]).group(1)
    labels = re.findall(rf"^(S\d+): Headline {topic}-", prompt, re.MULTILINE)
    return MatchDecision(stories=labels)


class Mocks:
    def __init__(self, updates):
        self.targets = {
            "select_split_updates": AsyncMock(return_value=list(updates)),
            "decide_story_match": AsyncMock(side_effect=answer_by_topic),
            "move_updates_to_new_story": AsyncMock(side_effect=["new-1", "new-2"]),
            "clear_story_overview": AsyncMock(),
            "generate_group_title": AsyncMock(return_value="A title"),
            "update_story_title": AsyncMock(),
            "write_story_overview": AsyncMock(return_value=True),
        }
        self._patches = [
            patch(f"api.domains.stories.service.split.{name}", mock)
            for name, mock in self.targets.items()
        ]

    def __getattr__(self, name):
        return self.targets[name]

    def __enter__(self):
        for p in self._patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in self._patches:
            p.stop()


async def test_plan_keeps_the_first_event_and_groups_the_others():
    updates = [
        upd("nvidia-1", _NVIDIA),
        upd("nvidia-2", _NVIDIA),
        upd("fed-1", _FED),
        upd("nvidia-3", _NVIDIA),
        upd("fed-2", _FED),
    ]
    with Mocks(updates) as m:
        plan = await plan_story_split("story", _DB)

    assert plan.groups == [["nvidia-1", "nvidia-2", "nvidia-3"], ["fed-1", "fed-2"]]
    assert plan.splits
    assert m.decide_story_match.await_count == 4


async def test_plan_shows_groups_by_first_update_ranked_by_similarity():
    updates = [upd("nvidia-1", _NVIDIA), upd("fed-1", _FED), upd("fed-2", _FED)]
    with Mocks(updates) as m:
        await plan_story_split("story", _DB)

    last_prompt = m.decide_story_match.await_args_list[-1].args[0]
    assert last_prompt.startswith(
        "New article:\nHeadline fed-2\nArticles: Article fed-2"
    )
    # The Fed group is closer, so it's shown first.
    assert "S1: Headline fed-1" in last_prompt
    assert "S2: Headline nvidia-1" in last_prompt


async def test_a_story_that_holds_together_does_not_split():
    updates = [upd("nvidia-1", _NVIDIA), upd("nvidia-2", None)]
    with Mocks(updates):
        plan = await plan_story_split("story", _DB)

    assert plan.groups == [["nvidia-1", "nvidia-2"]]
    assert not plan.splits


async def test_a_failed_call_fails_the_whole_plan():
    with Mocks([upd("nvidia-1", _NVIDIA), upd("fed-1", _FED)]) as m:
        m.decide_story_match.side_effect = RuntimeError("down")
        with pytest.raises(RuntimeError):
            await plan_story_split("story", _DB)


async def test_an_empty_story_plans_nothing():
    with Mocks([]):
        plan = await plan_story_split("story", _DB)

    assert plan.groups == []


async def test_describe_plan_lists_each_groups_headlines():
    updates = [upd("nvidia-1", _NVIDIA), upd("fed-1", _FED)]
    with Mocks(updates):
        lines = await describe_plan(
            SplitPlan(story_id="story", groups=[["nvidia-1"], ["fed-1", "gone"]]), _DB
        )

    assert lines == [
        "Story story: 2 groups",
        "  [main] 1 updates",
        "    - Headline nvidia-1",
        "  [new 1] 2 updates",
        "    - Headline fed-1",
    ]


async def test_apply_moves_other_groups_and_retitles_the_big_ones():
    updates = [
        upd("nvidia-1", _NVIDIA),
        upd("nvidia-2", _NVIDIA),
        upd("fed-1", _FED),
        upd("fed-2", _FED),
        upd("air-1", _FED),
    ]
    plan = SplitPlan(
        story_id="story",
        groups=[["nvidia-1", "nvidia-2"], ["fed-1", "fed-2"], ["air-1"]],
    )
    with Mocks(updates) as m:
        created = await apply_story_split(plan, _DB)

    assert created == ["new-1", "new-2"]
    assert m.move_updates_to_new_story.await_args_list == [
        call(["fed-1", "fed-2"], "tag-fed-1", _DB),
        call(["air-1"], "tag-air-1", _DB),
    ]
    m.clear_story_overview.assert_awaited_once_with("story", _DB)
    # Only stories with two or more updates get a new title.
    assert m.update_story_title.await_args_list == [
        call("story", "A title", _DB),
        call("new-1", "A title", _DB),
    ]
    assert m.write_story_overview.await_args_list == [
        call("story", _DB, check_title=False),
        call("new-1", _DB, check_title=False),
        call("new-2", _DB, check_title=False),
    ]


async def test_apply_skips_updates_no_longer_in_the_story():
    plan = SplitPlan(story_id="story", groups=[["nvidia-1"], ["fed-1"]])
    with Mocks([upd("nvidia-1", _NVIDIA)]) as m:
        created = await apply_story_split(plan, _DB)

    assert created == []
    m.move_updates_to_new_story.assert_not_awaited()
    m.clear_story_overview.assert_not_awaited()


async def test_a_failed_retitle_does_not_stop_the_others():
    updates = [upd(f"u{i}", _NVIDIA) for i in range(4)]
    plan = SplitPlan(story_id="story", groups=[["u0", "u1"], ["u2", "u3"]])
    with Mocks(updates) as m:
        m.generate_group_title.side_effect = [RuntimeError("down"), "Fed hike"]
        created = await apply_story_split(plan, _DB)

    assert created == ["new-1"]
    m.update_story_title.assert_awaited_once_with("new-1", "Fed hike", _DB)
