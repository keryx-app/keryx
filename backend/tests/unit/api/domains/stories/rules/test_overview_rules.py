"""Unit tests for api/domains/stories/rules/overview_rules.py."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from api.domains.stories.rules.overview_rules import (
    FIRST_UPDATES,
    LATEST_UPDATES,
    MAX_TLDR_CHARS,
    StoryOverview,
    build_overview_prompt,
    needs_overview,
    needs_tldr,
    prompt_updates,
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
        context([update(0, "Board meets"), update(2, "CEO resigns")])
    )

    assert prompt.splitlines() == [
        "Story title: Nvidia boardroom fight",
        "Updates, oldest first (date the update was first reported):",
        "- 2026-12-01: Board meets",
        "- 2026-12-03: CEO resigns",
    ]


def test_prompt_uses_article_titles_for_an_update_without_headline():
    titles = ["Title A", "Title B", "Title C", "Title D"]
    prompt = build_overview_prompt(context([update(0, "", titles)], title=None))

    assert prompt.splitlines() == [
        "Updates, oldest first (date the update was first reported):",
        "- 2026-12-01: Title A",
        "    also: Title B",
        "    also: Title C",
    ]


def test_prompt_marks_the_updates_it_leaves_out():
    updates = [update(i) for i in range(FIRST_UPDATES + LATEST_UPDATES + 2)]

    prompt = build_overview_prompt(context(updates))

    assert prompt.splitlines()[FIRST_UPDATES + 2] == "- ... 2 more updates ..."
    assert prompt.count("Headline") == FIRST_UPDATES + LATEST_UPDATES


def test_tldr_is_trimmed_to_single_spaces():
    assert StoryOverview(tldr="  One.\n Two.  ").tldr == "One. Two."


@pytest.mark.parametrize("tldr", ["   ", "x" * (MAX_TLDR_CHARS + 1)])
def test_tldr_must_be_present_and_short(tldr):
    with pytest.raises(ValidationError):
        StoryOverview(tldr=tldr)
