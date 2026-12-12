"""Unit tests for regrouping an oversized story's updates
(api/domains/stories/rules/split_rules.py)."""

from datetime import UTC, datetime

from api.domains.stories.rules.split_rules import (
    TITLE_HEADLINES,
    group_candidate,
    pick_group,
    title_headlines,
    update_name,
    update_summary,
)
from api.domains.stories.types import SplitUpdateItem


def upd(name, headline=True, titles=None) -> SplitUpdateItem:
    return SplitUpdateItem(
        id=name,
        tag_id="tag",
        headline=name if headline else None,
        first_entry_at=datetime(2026, 12, 1, tzinfo=UTC),
        article_titles=titles or [f"{name} article"],
        embeddings=[],
    )


def test_an_update_is_named_by_its_headline_or_newest_article():
    assert update_name(upd("Huang testifies")) == "Huang testifies"
    assert update_name(upd("x", headline=False, titles=["Newest", "Older"])) == "Newest"


def test_the_summary_lists_the_article_titles():
    assert update_summary(upd("x", titles=["A", "B"])) == "Articles: A; B"


def test_a_group_is_named_by_its_first_update_with_its_latest_ones():
    group = [upd("First"), upd("Second"), upd("Third"), upd("Fourth")]

    candidate = group_candidate(2, group)

    assert candidate.story_id == "2"
    assert candidate.title == "First"
    assert candidate.update_headlines == ["Fourth", "Third", "Second"]


def test_pick_group_takes_the_oldest_confirmed_group():
    assert pick_group(["3", "1"]) == 1
    assert pick_group([]) is None


def test_title_headlines_keep_the_first_and_latest_updates():
    short = [upd(f"U{i}") for i in range(3)]
    long = [upd(f"U{i}") for i in range(TITLE_HEADLINES + 5)]

    assert title_headlines(short) == ["U0", "U1", "U2"]
    picked = title_headlines(long)
    assert len(picked) == TITLE_HEADLINES
    assert picked[0] == "U0"
    assert picked[-1] == f"U{TITLE_HEADLINES + 4}"
