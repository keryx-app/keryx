"""Unit tests for api/domains/stories/rules/breaking_rules.py: the 24h
window, the breaking prompt and how Claude's verdicts are read."""

from datetime import UTC, datetime, timedelta

from api.domains.stories.rules.breaking_rules import (
    BREAKING_WINDOW,
    BreakingDecision,
    BreakingVerdict,
    build_breaking_prompt,
    is_actively_breaking,
    read_breaking_verdicts,
)
from api.domains.stories.types import BreakingCandidateItem

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def candidate(
    id_="u-1",
    *,
    headline="Earthquake strikes central Turkey",
    story_title=None,
    article_titles=("Magnitude 7.1 quake hits Turkey",),
    earlier_headlines=(),
):
    return BreakingCandidateItem(
        id=id_,
        story_title=story_title,
        headline=headline,
        article_titles=list(article_titles),
        earlier_headlines=list(earlier_headlines),
    )


def test_the_window_is_24_hours():
    assert timedelta(hours=24) == BREAKING_WINDOW


def test_a_breaking_update_is_active_inside_the_window():
    assert is_actively_breaking(True, NOW - timedelta(hours=23, minutes=59), NOW)


def test_a_breaking_update_expires_after_24_hours():
    assert not is_actively_breaking(True, NOW - timedelta(hours=24), NOW)
    assert not is_actively_breaking(True, NOW - timedelta(days=3), NOW)


def test_an_update_not_flagged_is_never_active():
    assert not is_actively_breaking(False, NOW - timedelta(minutes=5), NOW)


def test_the_prompt_labels_each_update_with_its_articles():
    prompt = build_breaking_prompt(
        [
            candidate("u-1"),
            candidate(
                "u-2",
                headline="Ukrainian drones hit refinery in Ryazan",
                story_title="Russia-Ukraine war",
                article_titles=("Drone strike on Ryazan refinery", "Fire at refinery"),
                earlier_headlines=("Russian strikes on Kyiv", "Talks in Istanbul"),
            ),
        ]
    )

    assert "B1: Earthquake strikes central Turkey" in prompt
    assert "B2: Ukrainian drones hit refinery in Ryazan" in prompt
    assert "  - Drone strike on Ryazan refinery" in prompt
    assert "  Story: Russia-Ukraine war" in prompt
    assert "  Earlier in this story: Russian strikes on Kyiv; Talks in Istanbul" in (
        prompt
    )


def test_the_prompt_marks_a_new_story():
    prompt = build_breaking_prompt([candidate()])

    assert "  New story: no earlier updates." in prompt


def test_the_prompt_uses_the_first_article_title_when_there_is_no_headline():
    prompt = build_breaking_prompt([candidate(headline=None)])

    assert "B1: Magnitude 7.1 quake hits Turkey" in prompt


def test_verdicts_map_labels_back_to_update_ids():
    candidates = [candidate("u-1"), candidate("u-2")]
    decision = BreakingDecision(
        verdicts=[
            BreakingVerdict(update="B1", breaking=True),
            BreakingVerdict(update="B2", breaking=False),
        ]
    )

    assert read_breaking_verdicts(candidates, decision) == {
        "u-1": True,
        "u-2": False,
    }


def test_a_missing_or_unknown_verdict_counts_as_not_breaking():
    candidates = [candidate("u-1"), candidate("u-2")]
    decision = BreakingDecision(
        verdicts=[
            BreakingVerdict(update="B7", breaking=True),
            BreakingVerdict(update=" B2 ", breaking=True),
        ]
    )

    assert read_breaking_verdicts(candidates, decision) == {
        "u-1": False,
        "u-2": True,
    }


def test_only_the_first_verdict_for_an_update_counts():
    decision = BreakingDecision(
        verdicts=[
            BreakingVerdict(update="B1", breaking=False),
            BreakingVerdict(update="B1", breaking=True),
        ]
    )

    assert read_breaking_verdicts([candidate("u-1")], decision) == {"u-1": False}
