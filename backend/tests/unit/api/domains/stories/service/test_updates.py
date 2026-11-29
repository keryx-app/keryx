"""Unit tests for api/domains/stories/service/updates.py. Data access and the Claude
call are mocked."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from api.domains.stories.rules.update_rules import (
    ArticleAssignment,
    NewUpdate,
    StoryUpdateDecision,
)
from api.domains.stories.service.updates import assign_story_updates
from api.domains.stories.types import (
    ContextArticleItem,
    ContextUpdateItem,
    StoryAssignmentContextItem,
)

_DB = "db-session"
_AT = datetime(2026, 11, 22, tzinfo=UTC)


def make_context(updates=True, articles=True):
    return StoryAssignmentContextItem(
        story_id="story-1",
        title=None,
        updates=[
            ContextUpdateItem(
                id="u1",
                headline="Huang resigns",
                first_entry_at=_AT,
                latest_entry_at=_AT,
                article_titles=["Huang quits"],
            )
        ]
        if updates
        else [],
        articles=[
            ContextArticleItem(
                id="a1",
                title="Huang rejoins",
                source_name="Reuters",
                date=_AT,
                content=None,
                tag_id="tag-1",
                story_update_id="u1",
            )
        ]
        if articles
        else [],
    )


def patches(context, decision=None):
    return {
        "select_story_assignment_context": AsyncMock(return_value=context),
        "decide_story_updates": AsyncMock(return_value=decision),
        "add_entries_to_story_update": AsyncMock(),
        "insert_update_into_story": AsyncMock(return_value="u-new"),
        "update_story_title": AsyncMock(),
    }


async def run(mocks):
    from contextlib import ExitStack

    with ExitStack() as stack:
        for name, mock in mocks.items():
            stack.enter_context(
                patch(f"api.domains.stories.service.updates.{name}", mock)
            )
        return await assign_story_updates("story-1", ["a1"], _DB)


async def test_creates_a_new_update_and_titles_the_story():
    decision = StoryUpdateDecision(
        assignments=[ArticleAssignment(article=1, update="N1")],
        new_updates=[NewUpdate(key="N1", headline="Huang rejoins Nvidia")],
        story_title="Jensen Huang scandal at Nvidia",
    )
    mocks = patches(make_context(), decision)

    plan = await run(mocks)

    mocks["insert_update_into_story"].assert_awaited_once_with(
        "story-1", "Huang rejoins Nvidia", "tag-1", ["a1"], _DB
    )
    mocks["update_story_title"].assert_awaited_once_with(
        "story-1", "Jensen Huang scandal at Nvidia", _DB
    )
    mocks["add_entries_to_story_update"].assert_not_awaited()
    assert len(plan.creates) == 1
    prompt = mocks["decide_story_updates"].await_args.args[0]
    assert "U1 (2026-11-22): Huang resigns" in prompt


async def test_does_nothing_when_the_answer_keeps_articles_in_place():
    decision = StoryUpdateDecision(
        assignments=[ArticleAssignment(article=1, update="U1")]
    )
    mocks = patches(make_context(), decision)

    plan = await run(mocks)

    assert plan.is_empty
    mocks["insert_update_into_story"].assert_not_awaited()
    mocks["update_story_title"].assert_not_awaited()


async def test_skips_the_call_without_earlier_updates_or_new_articles():
    for context in [None, make_context(updates=False), make_context(articles=False)]:
        mocks = patches(context)

        plan = await run(mocks)

        assert plan.is_empty
        mocks["decide_story_updates"].assert_not_awaited()
