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


async def test_settings_change_refreshes_feed_then_current_then_draft():
    calls = []
    with (
        patch(
            "api.services.briefings.refresh_feed_cache_for_user",
            AsyncMock(side_effect=lambda *_: calls.append("feed")),
        ),
        patch(
            "api.services.briefings.rebuild_current_briefing",
            AsyncMock(side_effect=lambda *_: calls.append("current")),
        ) as current,
        patch(
            "api.services.briefings.rebuild_briefing_draft",
            AsyncMock(side_effect=lambda *_: calls.append("draft")),
        ) as draft,
    ):
        await refresh_rankings_after_settings_change("user-id", "db")

    assert calls == ["feed", "current", "draft"]
    current.assert_awaited_once_with("user-id", "db")
    draft.assert_awaited_once_with("user-id", "db")


async def test_a_failing_current_briefing_does_not_skip_the_draft(caplog):
    db = AsyncMock()
    with (
        patch("api.services.briefings.refresh_feed_cache_for_user", AsyncMock()),
        patch(
            "api.services.briefings.rebuild_current_briefing",
            AsyncMock(side_effect=RuntimeError("boom")),
        ),
        patch("api.services.briefings.rebuild_briefing_draft", AsyncMock()) as draft,
    ):
        await refresh_rankings_after_settings_change("user-id", db)

    draft.assert_awaited_once_with("user-id", db)
    db.rollback.assert_awaited_once()
    assert "Failed to rebuild the current briefing" in caplog.text


async def test_a_failing_draft_does_not_fail_a_settings_change(caplog):
    db = AsyncMock()
    with (
        patch("api.services.briefings.refresh_feed_cache_for_user", AsyncMock()),
        patch(
            "api.services.briefings.rebuild_current_briefing", AsyncMock()
        ) as current,
        patch(
            "api.services.briefings.rebuild_briefing_draft",
            AsyncMock(side_effect=RuntimeError("boom")),
        ),
    ):
        await refresh_rankings_after_settings_change("user-id", db)

    current.assert_awaited_once_with("user-id", db)
    db.rollback.assert_awaited_once()
    assert "Failed to rebuild the briefing draft" in caplog.text
