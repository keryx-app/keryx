"""Unit tests for `set_tag_preferences` (api/services/users.py).

`list_tag_preferences` is thin orchestration over two crud calls and is
covered by the router integration tests; `set_tag_preferences` owns the
validation logic (duplicate ids, unknown ids) so it is tested here with the
crud layer mocked out.
"""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from api.services.users import (
    DuplicateTagIdsError,
    UnknownTagsError,
    mark_news_seen,
    set_tag_preferences,
)
from infrastructure.models.user import TagPreference


def tag(id_: str):
    return SimpleNamespace(
        id=id_, title=id_, category=SimpleNamespace(id="c", name="C")
    )


async def test_persists_and_returns_full_list_when_ids_are_known():
    with (
        patch(
            "api.services.users.select_tags_with_category",
            AsyncMock(return_value=[tag("football"), tag("cricket")]),
        ),
        patch(
            "api.services.users.replace_user_tag_preferences", AsyncMock()
        ) as mock_replace,
        patch(
            "api.services.users.select_user_tag_preferences",
            AsyncMock(return_value={"football": TagPreference.MUTED}),
        ),
        patch("api.services.users.refresh_rankings_after_settings_change", AsyncMock()),
    ):
        result = await set_tag_preferences(
            "user-id",
            [("football", TagPreference.MUTED), ("cricket", TagPreference.NORMAL)],
            "db",
        )

    mock_replace.assert_awaited_once_with(
        "user-id",
        {"football": TagPreference.MUTED, "cricket": TagPreference.NORMAL},
        "db",
    )
    assert {item.id: item.preference for item in result} == {
        "football": TagPreference.MUTED,
        "cricket": TagPreference.NORMAL,
    }


async def test_raises_on_unknown_tag_id():
    with (
        patch(
            "api.services.users.select_tags_with_category",
            AsyncMock(return_value=[tag("football")]),
        ),
        patch(
            "api.services.users.replace_user_tag_preferences", AsyncMock()
        ) as mock_replace,
        pytest.raises(UnknownTagsError) as exc,
    ):
        await set_tag_preferences(
            "user-id", [("does-not-exist", TagPreference.MUTED)], "db"
        )

    assert exc.value.unknown_ids == {"does-not-exist"}
    mock_replace.assert_not_awaited()


async def test_raises_on_duplicate_tag_id():
    with (
        patch(
            "api.services.users.select_tags_with_category",
            AsyncMock(return_value=[tag("football")]),
        ),
        patch(
            "api.services.users.replace_user_tag_preferences", AsyncMock()
        ) as mock_replace,
        pytest.raises(DuplicateTagIdsError) as exc,
    ):
        await set_tag_preferences(
            "user-id",
            [
                ("football", TagPreference.MUTED),
                ("football", TagPreference.PRIORITY),
            ],
            "db",
        )

    assert exc.value.duplicate_ids == {"football"}
    mock_replace.assert_not_awaited()


async def test_empty_request_clears_everything():
    with (
        patch(
            "api.services.users.select_tags_with_category",
            AsyncMock(return_value=[]),
        ),
        patch(
            "api.services.users.replace_user_tag_preferences", AsyncMock()
        ) as mock_replace,
        patch(
            "api.services.users.select_user_tag_preferences",
            AsyncMock(return_value={}),
        ),
        patch("api.services.users.refresh_rankings_after_settings_change", AsyncMock()),
    ):
        result = await set_tag_preferences("user-id", [], "db")

    assert result == []
    mock_replace.assert_awaited_once_with("user-id", {}, "db")


async def test_set_tag_preferences_refreshes_the_feed_cache():
    with (
        patch(
            "api.services.users.select_tags_with_category",
            AsyncMock(return_value=[tag("football")]),
        ),
        patch("api.services.users.replace_user_tag_preferences", AsyncMock()),
        patch(
            "api.services.users.select_user_tag_preferences",
            AsyncMock(return_value={"football": TagPreference.MUTED}),
        ),
        patch(
            "api.services.users.refresh_rankings_after_settings_change", AsyncMock()
        ) as refresh_mock,
    ):
        await set_tag_preferences("user-id", [("football", TagPreference.MUTED)], "db")

    refresh_mock.assert_awaited_once_with("user-id", "db")


async def test_mark_news_seen_stamps_now_and_returns_the_previous_visit():
    now = datetime(2026, 11, 26, 9, 0, tzinfo=UTC)
    previous = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
    with patch(
        "api.services.users.update_user_last_seen_at",
        AsyncMock(return_value=previous),
    ) as update:
        assert await mark_news_seen("user-id", "db", now=now) == previous

    update.assert_awaited_once_with("user-id", now, "db")
