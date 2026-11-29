"""Unit tests for api/domains/stories/rules/text_rules.py. Pure functions."""

from datetime import UTC, datetime, timedelta

from api.domains.stories.rules.text_rules import needs_story_text
from api.domains.stories.types import StoryTextRow

NOW = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)


def text(
    *,
    headline: str | None = "Headline",
    summary: str | None = None,
    failed_minutes_ago: float | None = None,
) -> StoryTextRow:
    return StoryTextRow(
        item_id="story-1",
        headline=headline,
        summary=summary,
        generated_at=NOW - timedelta(hours=3) if summary else None,
        failed_at=(
            NOW - timedelta(minutes=failed_minutes_ago)
            if failed_minutes_ago is not None
            else None
        ),
    )


def test_an_update_without_a_summary_needs_one():
    assert needs_story_text(text(), NOW)
    assert needs_story_text(text(headline=None), NOW)


def test_an_update_with_a_summary_never_needs_another():
    assert not needs_story_text(text(summary="Summary."), NOW)


def test_an_id_that_is_no_longer_an_update_needs_nothing():
    assert not needs_story_text(None, NOW)


def test_a_failure_within_the_hour_blocks_a_retry():
    assert not needs_story_text(text(failed_minutes_ago=59), NOW)


def test_a_failure_over_an_hour_ago_allows_a_retry():
    assert needs_story_text(text(failed_minutes_ago=60), NOW)
