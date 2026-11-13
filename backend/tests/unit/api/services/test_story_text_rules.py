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
    publisher_count: int | None = 2,
    failed_minutes_ago: float | None = None,
) -> StoryTextRow:
    return StoryTextRow(
        item_id="story-1",
        headline=headline,
        summary="Summary." if headline else None,
        publisher_count=publisher_count,
        generated_at=NOW - timedelta(hours=3) if headline else None,
        failed_at=(
            NOW - timedelta(minutes=failed_minutes_ago)
            if failed_minutes_ago is not None
            else None
        ),
    )


def test_a_story_without_text_needs_it():
    assert needs_story_text(1, None, NOW)


def test_a_story_whose_publishers_have_not_doubled_does_not_need_it():
    assert not needs_story_text(3, text(publisher_count=2), NOW)


def test_a_story_whose_publishers_have_doubled_needs_it():
    assert needs_story_text(4, text(publisher_count=2), NOW)


def test_a_failure_within_the_hour_blocks_a_retry():
    assert not needs_story_text(1, text(headline=None, failed_minutes_ago=59), NOW)


def test_a_failure_over_an_hour_ago_allows_a_retry():
    assert needs_story_text(1, text(headline=None, failed_minutes_ago=60), NOW)


def test_a_recent_failure_also_blocks_a_doubled_regeneration():
    assert not needs_story_text(10, text(publisher_count=2, failed_minutes_ago=10), NOW)


def test_an_old_failure_with_doubled_publishers_regenerates():
    assert needs_story_text(10, text(publisher_count=2, failed_minutes_ago=90), NOW)


@pytest.mark.parametrize(
    "tier", [BriefingTier.LEAD, BriefingTier.TOPICS, BriefingTier.WORLD]
)
def test_a_text_tier_item_without_text_is_pending(tier):
    assert is_summary_pending(tier, None)


def test_an_also_item_is_never_pending():
    assert not is_summary_pending(BriefingTier.ALSO, None)


def test_an_item_with_text_is_not_pending():
    assert not is_summary_pending(BriefingTier.LEAD, text())


def test_an_item_whose_generation_failed_is_not_pending():
    assert not is_summary_pending(
        BriefingTier.LEAD, text(headline=None, failed_minutes_ago=90)
    )
