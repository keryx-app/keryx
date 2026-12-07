"""Unit tests for api/domains/stories/rules/overview_rules.py."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from api.domains.stories.rules.overview_rules import (
    FIRST_UPDATES,
    LATEST_UPDATES,
    MAX_TITLE_CHARS,
    MAX_TLDR_CHARS,
    StoryOverview,
    TitleAnswer,
    TldrAnswer,
    accepted_title,
    build_overview_prompt,
    is_near_duplicate,
    needs_overview,
    needs_title_check,
    needs_tldr,
    overview_output_type,
    prompt_updates,
    title_in_cooldown,
)
from api.domains.stories.types import OverviewContextItem, OverviewUpdateItem

DAY = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def update(index, headline=None, titles=()):
    return OverviewUpdateItem(
        headline=headline if headline is not None else f"Headline {index}",
        first_entry_at=DAY + timedelta(days=index),
        article_titles=list(titles),
    )


def context(updates, title="Nvidia boardroom fight"):
    return OverviewContextItem(
        story_id="s-1",
        title=title,
        title_updated_at=None,
        tldr=None,
        overview_update_count=None,
        updates=updates,
    )


@pytest.mark.parametrize(
    ("update_count", "overview_update_count", "expected"),
    [
        (1, None, False),  # a single update never needs one
        (2, None, True),  # the title check (KER-283) starts at two
        (3, 2, True),  # a new update
        (3, 3, False),  # already written for this count; retries are no-ops
        (5, 3, True),  # a merge adds several updates at once
        (2, 3, True),  # a re-split or move can lower the count
        (1, 3, False),
    ],
)
def test_needs_overview(update_count, overview_update_count, expected):
    assert needs_overview(update_count, overview_update_count) is expected


def test_only_stories_with_three_updates_get_a_tldr():
    assert not needs_tldr(2)
    assert needs_tldr(3)
    assert needs_tldr(30)


def test_prompt_shows_every_update_of_a_short_story():
    updates = [update(i) for i in range(FIRST_UPDATES + LATEST_UPDATES)]

    assert prompt_updates(updates) == (updates, 0, [])


def test_prompt_shows_the_first_and_latest_updates_of_a_long_story():
    updates = [update(i) for i in range(FIRST_UPDATES + LATEST_UPDATES + 4)]

    first, skipped, latest = prompt_updates(updates)

    assert first == updates[:FIRST_UPDATES]
    assert skipped == 4
    assert latest == updates[-LATEST_UPDATES:]


def test_prompt_lists_the_title_and_dated_headlines_oldest_first():
    prompt = build_overview_prompt(
        context([update(0, "Board meets"), update(2, "CEO resigns")]),
        ask_title=False,
        ask_tldr=True,
    )

    assert prompt.splitlines() == [
        "Story title: Nvidia boardroom fight",
        "Updates, oldest first (date the update was first reported):",
        "- 2026-12-01: Board meets",
        "- 2026-12-03: CEO resigns",
        "",
        "Write the TLDR.",
    ]


@pytest.mark.parametrize(
    ("ask_title", "ask_tldr", "tasks"),
    [
        (True, True, ["Check the story title", "Write the TLDR."]),
        (True, False, ["Check the story title"]),
        (False, True, ["Write the TLDR."]),
    ],
)
def test_prompt_ends_with_the_tasks_asked(ask_title, ask_tldr, tasks):
    prompt = build_overview_prompt(
        context([update(0), update(1)]), ask_title=ask_title, ask_tldr=ask_tldr
    )

    tail = prompt.split("\n\n")[-1].splitlines()
    assert len(tail) == len(tasks)
    assert all(line.startswith(task) for line, task in zip(tail, tasks, strict=True))


def test_prompt_uses_article_titles_for_an_update_without_headline():
    titles = ["Title A", "Title B", "Title C", "Title D"]
    prompt = build_overview_prompt(
        context([update(0, "", titles)], title=None), ask_title=False, ask_tldr=True
    )

    assert prompt.splitlines()[:4] == [
        "Updates, oldest first (date the update was first reported):",
        "- 2026-12-01: Title A",
        "    also: Title B",
        "    also: Title C",
    ]


def test_prompt_marks_the_updates_it_leaves_out():
    updates = [update(i) for i in range(FIRST_UPDATES + LATEST_UPDATES + 2)]

    prompt = build_overview_prompt(context(updates), ask_title=False, ask_tldr=True)

    assert prompt.splitlines()[FIRST_UPDATES + 2] == "- ... 2 more updates ..."
    assert prompt.count("Headline") == FIRST_UPDATES + LATEST_UPDATES


def test_tldr_is_trimmed_to_single_spaces():
    assert TldrAnswer(tldr="  One.\n Two.  ").tldr == "One. Two."


@pytest.mark.parametrize("tldr", ["   ", "x" * (MAX_TLDR_CHARS + 1)])
def test_tldr_must_be_present_and_short(tldr):
    with pytest.raises(ValidationError):
        TldrAnswer(tldr=tldr)


@pytest.mark.parametrize(
    ("ask_title", "ask_tldr", "expected"),
    [
        (True, True, StoryOverview),
        (True, False, TitleAnswer),
        (False, True, TldrAnswer),
    ],
)
def test_the_call_answers_only_what_it_was_asked(ask_title, ask_tldr, expected):
    assert overview_output_type(ask_title=ask_title, ask_tldr=ask_tldr) is expected


def test_a_full_answer_needs_both_parts():
    with pytest.raises(ValidationError):
        StoryOverview(title_verdict="keep")
    with pytest.raises(ValidationError):
        StoryOverview(tldr="One. Two.")


@pytest.mark.parametrize("title", [None, "", "   "])
def test_a_reason_to_change_the_title_needs_a_new_title(title):
    with pytest.raises(ValidationError):
        TitleAnswer(title_verdict="scope_changed", title=title)


def test_keep_needs_no_title():
    assert TitleAnswer(title_verdict="keep").title is None


NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("title_updated_at", "expected"),
    [
        (None, False),  # titles from before KER-283 aren't in a cooldown
        (NOW - timedelta(hours=1), True),
        (NOW - timedelta(hours=23, minutes=59), True),
        (NOW - timedelta(hours=24), False),
        (NOW - timedelta(days=5), False),
    ],
)
def test_a_title_cools_down_for_24_hours(title_updated_at, expected):
    assert title_in_cooldown(title_updated_at, NOW) is expected


def test_only_a_title_out_of_its_cooldown_is_checked():
    assert needs_title_check("Nvidia boardroom fight", None, NOW)
    assert needs_title_check("Nvidia boardroom fight", NOW - timedelta(days=2), NOW)
    assert not needs_title_check("Nvidia boardroom fight", NOW, NOW)
    assert not needs_title_check(None, None, NOW)


@pytest.mark.parametrize(
    ("current", "new", "expected"),
    [
        ("Jensen Huang scandal at Nvidia", "Jensen Huang Scandal at Nvidia", True),
        ("Jensen Huang scandal at Nvidia", "Jensen Huang scandal at Nvidia.", True),
        ("Nvidia's boardroom fight", "Nvidia boardroom fight", True),
        ("Nvidia’s boardroom fight", "Nvidia boardroom fight", True),
        ("Jensen Huang scandal at Nvidia", "Huang scandal at Nvidia", True),
        (
            "Jensen Huang scandal at Nvidia",
            "SEC probe of Jensen Huang and Nvidia",
            False,
        ),
        ("Jensen Huang scandal at Nvidia", "SEC probe into chipmakers", False),
        ("Lisbon transit strike", "Portugal general strike", False),
    ],
)
def test_near_duplicate_titles(current, new, expected):
    assert is_near_duplicate(current, new) is expected


def test_keep_leaves_the_title():
    answer = TitleAnswer(title_verdict="keep", title="SEC probe into chipmakers")

    assert accepted_title(answer, "Jensen Huang scandal at Nvidia") is None


def test_a_reasoned_new_title_is_taken_cleaned():
    answer = TitleAnswer(
        title_verdict="scope_changed", title='  "SEC probe into   chipmakers"  '
    )

    assert (
        accepted_title(answer, "Jensen Huang scandal at Nvidia")
        == "SEC probe into chipmakers"
    )


def test_a_near_duplicate_new_title_is_dropped():
    answer = TitleAnswer(
        title_verdict="misleading", title="Jensen Huang Scandal At Nvidia"
    )

    assert accepted_title(answer, "Jensen Huang scandal at Nvidia") is None


def test_a_new_title_of_only_quotes_is_dropped():
    answer = TitleAnswer(title_verdict="subject_changed", title='""')

    assert accepted_title(answer, "Jensen Huang scandal at Nvidia") is None


def test_a_long_new_title_is_trimmed():
    answer = TitleAnswer(title_verdict="subject_changed", title="word " * 100)

    assert len(accepted_title(answer, "Nvidia boardroom fight")) <= MAX_TITLE_CHARS
