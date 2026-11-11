"""Unit tests for the trigger helpers in api/services/briefings.py."""

from unittest.mock import AsyncMock, patch

from api.services.briefings import (
    refresh_rankings_after_settings_change,
    refresh_reader_rankings,
)


async def test_refresh_reader_rankings_refreshes_the_feed_then_the_draft():
    with (
        patch(
            "api.services.briefings.refresh_feed_cache_for_user", AsyncMock()
        ) as feed,
        patch("api.services.briefings.rebuild_briefing_draft", AsyncMock()) as draft,
    ):
        await refresh_reader_rankings("user-id", "db")

    feed.assert_awaited_once_with("user-id", "db")
    draft.assert_awaited_once_with("user-id", "db")


async def test_a_failing_draft_never_fails_the_feed_refresh(caplog):
    db = AsyncMock()
    with (
        patch(
            "api.services.briefings.refresh_feed_cache_for_user", AsyncMock()
        ) as feed,
        patch(
            "api.services.briefings.rebuild_briefing_draft",
            AsyncMock(side_effect=RuntimeError("boom")),
        ),
    ):
        await refresh_reader_rankings("user-id", db)

    feed.assert_awaited_once()
    db.rollback.assert_awaited_once()
    assert "Failed to rebuild the briefing" in caplog.text


async def test_settings_change_refreshes_feed_draft_and_current():
    with (
        patch(
            "api.services.briefings.refresh_feed_cache_for_user", AsyncMock()
        ) as feed,
        patch("api.services.briefings.rebuild_briefing_draft", AsyncMock()) as draft,
        patch(
            "api.services.briefings.rebuild_current_briefing", AsyncMock()
        ) as current,
    ):
        await refresh_rankings_after_settings_change("user-id", "db")

    feed.assert_awaited_once_with("user-id", "db")
    draft.assert_awaited_once_with("user-id", "db")
    current.assert_awaited_once_with("user-id", "db")


async def test_a_failing_briefing_never_fails_a_settings_change(caplog):
    db = AsyncMock()
    with (
        patch("api.services.briefings.refresh_feed_cache_for_user", AsyncMock()),
        patch(
            "api.services.briefings.rebuild_briefing_draft",
            AsyncMock(side_effect=RuntimeError("boom")),
        ),
        patch(
            "api.services.briefings.rebuild_current_briefing", AsyncMock()
        ) as current,
    ):
        await refresh_rankings_after_settings_change("user-id", db)

    current.assert_not_awaited()
    db.rollback.assert_awaited_once()
    assert "Failed to rebuild the briefing" in caplog.text
