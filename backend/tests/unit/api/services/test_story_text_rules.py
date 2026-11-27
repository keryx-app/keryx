"""Unit tests for api/services/story_text_rules.py. Pure functions."""

from datetime import UTC, datetime, timedelta

import pytest

from api.crud.story_texts import StoryTextRow
from api.services.story_text_rules import is_summary_pending, needs_story_text
from infrastructure.models.briefing import BriefingTier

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


@pytest.mark.parametrize(
    "tier", [BriefingTier.LEAD, BriefingTier.TOPICS, BriefingTier.WORLD]
)
def test_a_text_tier_item_without_a_summary_is_pending(tier):
    assert is_summary_pending(tier, text())


def test_an_item_that_is_no_longer_an_update_is_not_pending():
    assert not is_summary_pending(BriefingTier.LEAD, None)


def test_an_also_item_is_never_pending():
    assert not is_summary_pending(BriefingTier.ALSO, text())


def test_an_item_with_a_summary_is_not_pending():
    assert not is_summary_pending(BriefingTier.LEAD, text(summary="Summary."))


def test_an_item_whose_generation_failed_is_not_pending():
    assert not is_summary_pending(BriefingTier.LEAD, text(failed_minutes_ago=90))
