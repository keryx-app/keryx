"""Unit tests for the "same story?" check's pure rules
(api/domains/stories/rules/match_rules.py)."""

from datetime import UTC, datetime

from api.domains.stories.rules.match_rules import (
    MAX_CANDIDATES,
    SUMMARY_CHARS,
    MatchDecision,
    build_match_prompt,
    read_match_decision,
    top_candidates,
)
from api.domains.stories.types import MatchCandidateItem, MatchedStoryItem


def story(id_, day, matched) -> MatchedStoryItem:
    return MatchedStoryItem(
        id=id_,
        created_at=datetime(2026, 12, day, tzinfo=UTC),
        article_count=2,
        matched_entry_ids=matched,
    )


def candidate(story_id, title=None, headlines=("Latest",)) -> MatchCandidateItem:
    return MatchCandidateItem(
        story_id=story_id, title=title, update_headlines=list(headlines)
    )


def test_top_candidates_ranks_by_best_matched_article_then_age():
    stories = [
        story("weak", 1, ["w"]),
        story("strong-young", 9, ["s1", "w2"]),
        story("strong-old", 2, ["s2"]),
    ]
    scores = {"w": 0.86, "w2": 0.85, "s1": 0.93, "s2": 0.93}

    ranked = top_candidates(stories, scores)

    assert [s.id for s in ranked] == ["strong-old", "strong-young", "weak"]


def test_top_candidates_keeps_at_most_the_limit():
    stories = [story(f"s{i}", i + 1, [f"e{i}"]) for i in range(MAX_CANDIDATES + 3)]
    scores = {f"e{i}": 0.85 + i / 100 for i in range(MAX_CANDIDATES + 3)}

    ranked = top_candidates(stories, scores)

    assert len(ranked) == MAX_CANDIDATES
    assert ranked[0].id == f"s{MAX_CANDIDATES + 2}"


def test_prompt_shows_the_article_and_labelled_candidates():
    prompt = build_match_prompt(
        "Fed raises interest rates",
        "The Federal Reserve raised rates despite pressure.",
        [
            candidate(
                "a", "Jensen Huang scandal at Nvidia", ["Huang rehired", "Probe"]
            ),
            candidate("b", None, ["Fed likely to raise rates"]),
        ],
    )

    assert prompt.startswith("New article:\nFed raises interest rates\n")
    assert "The Federal Reserve raised rates despite pressure." in prompt
    assert "S1: Jensen Huang scandal at Nvidia\n  - Huang rehired\n  - Probe" in prompt
    # Without a title, a candidate is named by its latest update.
    assert "S2: Fed likely to raise rates" in prompt


def test_prompt_trims_the_summary_and_skips_a_missing_one():
    long = build_match_prompt("Headline", "x" * (SUMMARY_CHARS + 50), [candidate("a")])
    bare = build_match_prompt("Headline", None, [candidate("a")])

    assert "x" * SUMMARY_CHARS + "\n" in long
    assert "x" * (SUMMARY_CHARS + 1) not in long
    assert bare.startswith("New article:\nHeadline\n\nCandidate stories:")


def test_decision_maps_labels_to_story_ids_in_label_order():
    candidates = [candidate("a"), candidate("b"), candidate("c")]

    confirmed = read_match_decision(candidates, MatchDecision(stories=["S3", "S1"]))

    assert confirmed == ["a", "c"]


def test_decision_ignores_unknown_and_repeated_labels():
    candidates = [candidate("a"), candidate("b")]

    confirmed = read_match_decision(
        candidates, MatchDecision(stories=["S9", " s2 ", "S2", "U1", ""])
    )

    assert confirmed == ["b"]


def test_an_empty_decision_confirms_nothing():
    assert read_match_decision([candidate("a")], MatchDecision(stories=[])) == []
