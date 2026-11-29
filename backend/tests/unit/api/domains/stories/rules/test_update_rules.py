"""Unit tests for api/domains/stories/rules/update_rules.py: the assignment prompt
and how Claude's answer becomes a plan."""

from datetime import UTC, datetime

from api.domains.stories.rules.update_rules import (
    MAX_HEADLINE_CHARS,
    ArticleAssignment,
    NewUpdate,
    StoryUpdateDecision,
    build_assignment_prompt,
    plan_assignment,
)
from api.domains.stories.types import (
    ContextArticleItem,
    ContextUpdateItem,
    StoryAssignmentContextItem,
)


def update(id_, day, headline=None, titles=("Earlier article",)):
    return ContextUpdateItem(
        id=id_,
        headline=headline,
        first_entry_at=datetime(2026, 11, day, tzinfo=UTC),
        latest_entry_at=datetime(2026, 11, day, tzinfo=UTC),
        article_titles=list(titles),
    )


def article(id_, title="New article", update_id="u-latest", tag_id="tag-1"):
    return ContextArticleItem(
        id=id_,
        title=title,
        source_name="Reuters",
        date=datetime(2026, 11, 25, tzinfo=UTC),
        content="Body " * 100,
        tag_id=tag_id,
        story_update_id=update_id,
    )


def context(updates=None, articles=None, title=None):
    return StoryAssignmentContextItem(
        story_id="story-1",
        title=title,
        updates=updates or [update("u-first", 20), update("u-latest", 22)],
        articles=articles or [article("a1"), article("a2")],
    )


def decide(assignments, new_updates=(), story_title=None):
    return StoryUpdateDecision(
        assignments=[ArticleAssignment(article=a, update=u) for a, u in assignments],
        new_updates=[NewUpdate(key=k, headline=h) for k, h in new_updates],
        story_title=story_title,
    )


def test_prompt_labels_updates_oldest_first_and_numbers_articles():
    prompt = build_assignment_prompt(
        context(
            updates=[
                update("u1", 20, "Huang resigns", ["Huang quits", "CEO out"]),
                update("u2", 22, None, ["Senators react"]),
            ],
            articles=[article("a1", "Huang rejoins Nvidia")],
        )
    )

    assert "U1 (2026-11-20): Huang resigns" in prompt
    assert "  - Huang quits" in prompt
    assert "U2 (2026-11-22): Senators react" in prompt
    assert "1. [Reuters, 2026-11-25] Huang rejoins Nvidia" in prompt
    assert ("Body " * 100).strip()[:300] in prompt
    assert "has no title yet" in prompt


def test_prompt_says_to_leave_an_existing_title_alone():
    prompt = build_assignment_prompt(context(title="Jensen Huang scandal"))

    assert "Story title: Jensen Huang scandal. Leave story_title empty." in prompt


def test_articles_covering_their_current_update_stay():
    plan = plan_assignment(context(), decide([(1, "U2"), (2, "U2")]))

    assert plan.is_empty


def test_an_article_covering_an_older_update_moves_there():
    plan = plan_assignment(context(title="T"), decide([(1, "U1"), (2, "U2")]))

    assert plan.moves == {"u-first": ["a1"]}
    assert plan.creates == []


def test_new_developments_with_one_key_become_one_new_update():
    plan = plan_assignment(
        context(),
        decide(
            [(1, "N1"), (2, "N1")],
            new_updates=[("N1", "  Huang rejoins Nvidia as CEO  ")],
            story_title="Jensen Huang scandal at Nvidia",
        ),
    )

    [created] = plan.creates
    assert created.headline == "Huang rejoins Nvidia as CEO"
    assert created.entry_ids == ["a1", "a2"]
    assert created.tag_id == "tag-1"
    assert plan.story_title == "Jensen Huang scandal at Nvidia"


def test_unknown_missing_and_repeated_answers_leave_articles_in_place():
    plan = plan_assignment(
        context(title="T"),
        decide([(1, "U9"), (1, "U1"), (7, "U1"), (2, "N5")]),
    )

    assert plan.is_empty


def test_first_answer_for_an_article_wins():
    plan = plan_assignment(context(title="T"), decide([(1, "U1"), (1, "U2")]))

    assert plan.moves == {"u-first": ["a1"]}


def test_a_blank_headline_falls_back_to_the_earliest_article_title():
    plan = plan_assignment(
        context(articles=[article("a1", "First title"), article("a2")]),
        decide([(1, "N1"), (2, "N1")], new_updates=[("N1", "   ")]),
    )

    assert plan.creates[0].headline == "First title"


def test_headlines_are_capped():
    plan = plan_assignment(
        context(), decide([(1, "N1")], new_updates=[("N1", "x" * 500)])
    )

    assert len(plan.creates[0].headline) == MAX_HEADLINE_CHARS


def test_a_new_update_takes_its_first_tagged_articles_tag_or_is_dropped():
    tagged = plan_assignment(
        context(articles=[article("a1", tag_id=None), article("a2", tag_id="t2")]),
        decide([(1, "N1"), (2, "N1")], new_updates=[("N1", "H")]),
    )
    untagged = plan_assignment(
        context(articles=[article("a1", tag_id=None)]),
        decide([(1, "N1")], new_updates=[("N1", "H")]),
    )

    assert tagged.creates[0].tag_id == "t2"
    assert untagged.creates == []


def test_the_story_title_needs_two_updates_and_no_existing_title():
    one_update = context(updates=[update("u-latest", 22)])
    stays_single = plan_assignment(one_update, decide([(1, "U1")], story_title="T"))
    becomes_two = plan_assignment(
        one_update,
        decide([(1, "N1")], new_updates=[("N1", "H")], story_title="Huang scandal"),
    )
    already_titled = plan_assignment(
        context(title="Kept"), decide([(1, "U2")], story_title="New")
    )
    already_two = plan_assignment(context(), decide([], story_title="  Arc  "))

    assert stays_single.story_title is None
    assert becomes_two.story_title == "Huang scandal"
    assert already_titled.story_title is None
    assert already_two.story_title == "Arc"
