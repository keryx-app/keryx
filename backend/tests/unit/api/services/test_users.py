"""Unit tests for `subscribe_to_news_sources` (api/services/users.py).

`list_subscribed_news_sources` is a pure pass-through to
`select_user_news_sources` with no branching, so it's covered by the
integration test for that crud function rather than duplicated here.
`subscribe_to_news_sources`, however, has real logic -- deciding whether the
requested ids are all known before delegating the replace -- so it's tested
here in isolation, with the crud (data-access) layer mocked out.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from api.services.users import (
    UnknownNewsSourcesError,
    UnknownTagsError,
    subscribe_to_news_sources,
    subscribe_to_tags,
)


def make_source(id_: str) -> SimpleNamespace:
    """A stand-in for a `NewsSource` row -- only `.id` is read by the code
    under test."""
    return SimpleNamespace(id=id_)


async def test_subscribe_to_news_sources_updates_and_returns_result_when_ids_known():
    known_sources = [make_source("reuters-id"), make_source("ap-id")]
    with (
        patch(
            "api.services.users.select_news_sources_by_ids",
            AsyncMock(return_value=known_sources),
        ) as mock_select,
        patch(
            "api.services.users.update_user_news_sources",
            AsyncMock(return_value=["updated-sources"]),
        ) as mock_update,
    ):
        result = await subscribe_to_news_sources(
            "user-id", ["reuters-id", "ap-id"], "db-session"
        )

    assert result == ["updated-sources"]
    mock_select.assert_awaited_once_with(["reuters-id", "ap-id"], "db-session")
    mock_update.assert_awaited_once_with("user-id", known_sources, "db-session")


async def test_subscribe_to_news_sources_raises_when_some_ids_are_unknown():
    known_sources = [make_source("reuters-id")]
    with (
        patch(
            "api.services.users.select_news_sources_by_ids",
            AsyncMock(return_value=known_sources),
        ),
        patch(
            "api.services.users.update_user_news_sources", AsyncMock()
        ) as mock_update,
        pytest.raises(UnknownNewsSourcesError) as exc_info,
    ):
        await subscribe_to_news_sources(
            "user-id", ["reuters-id", "does-not-exist"], "db-session"
        )

    assert exc_info.value.unknown_ids == {"does-not-exist"}
    mock_update.assert_not_awaited()


async def test_subscribe_to_news_sources_raises_with_all_unknown_ids_when_none_match():
    with (
        patch(
            "api.services.users.select_news_sources_by_ids",
            AsyncMock(return_value=[]),
        ),
        patch(
            "api.services.users.update_user_news_sources", AsyncMock()
        ) as mock_update,
        pytest.raises(UnknownNewsSourcesError) as exc_info,
    ):
        await subscribe_to_news_sources(
            "user-id", ["unknown-1", "unknown-2"], "db-session"
        )

    assert exc_info.value.unknown_ids == {"unknown-1", "unknown-2"}
    mock_update.assert_not_awaited()


async def test_subscribe_to_news_sources_with_empty_ids_clears_selection():
    with (
        patch(
            "api.services.users.select_news_sources_by_ids",
            AsyncMock(return_value=[]),
        ) as mock_select,
        patch(
            "api.services.users.update_user_news_sources",
            AsyncMock(return_value=[]),
        ) as mock_update,
    ):
        result = await subscribe_to_news_sources("user-id", [], "db-session")

    assert result == []
    mock_select.assert_awaited_once_with([], "db-session")
    mock_update.assert_awaited_once_with("user-id", [], "db-session")


def make_tag(id_: str) -> SimpleNamespace:
    """A stand-in for a `Tag` row -- only `.id` is read by the code under
    test."""
    return SimpleNamespace(id=id_)


async def test_subscribe_to_tags_updates_and_returns_result_when_ids_known():
    known_tags = [make_tag("football-id"), make_tag("basketball-id")]
    with (
        patch(
            "api.services.users.select_tags_by_ids",
            AsyncMock(return_value=known_tags),
        ) as mock_select,
        patch(
            "api.services.users.update_user_tags",
            AsyncMock(return_value=["updated-tags"]),
        ) as mock_update,
    ):
        result = await subscribe_to_tags(
            "user-id", ["football-id", "basketball-id"], "db-session"
        )

    assert result == ["updated-tags"]
    mock_select.assert_awaited_once_with(["football-id", "basketball-id"], "db-session")
    mock_update.assert_awaited_once_with("user-id", known_tags, "db-session")


async def test_subscribe_to_tags_raises_when_some_ids_are_unknown():
    known_tags = [make_tag("football-id")]
    with (
        patch(
            "api.services.users.select_tags_by_ids",
            AsyncMock(return_value=known_tags),
        ),
        patch("api.services.users.update_user_tags", AsyncMock()) as mock_update,
        pytest.raises(UnknownTagsError) as exc_info,
    ):
        await subscribe_to_tags(
            "user-id", ["football-id", "does-not-exist"], "db-session"
        )

    assert exc_info.value.unknown_ids == {"does-not-exist"}
    mock_update.assert_not_awaited()


async def test_subscribe_to_tags_raises_with_all_unknown_ids_when_none_match():
    with (
        patch(
            "api.services.users.select_tags_by_ids",
            AsyncMock(return_value=[]),
        ),
        patch("api.services.users.update_user_tags", AsyncMock()) as mock_update,
        pytest.raises(UnknownTagsError) as exc_info,
    ):
        await subscribe_to_tags("user-id", ["unknown-1", "unknown-2"], "db-session")

    assert exc_info.value.unknown_ids == {"unknown-1", "unknown-2"}
    mock_update.assert_not_awaited()


async def test_subscribe_to_tags_with_empty_ids_clears_selection():
    with (
        patch(
            "api.services.users.select_tags_by_ids",
            AsyncMock(return_value=[]),
        ) as mock_select,
        patch(
            "api.services.users.update_user_tags",
            AsyncMock(return_value=[]),
        ) as mock_update,
    ):
        result = await subscribe_to_tags("user-id", [], "db-session")

    assert result == []
    mock_select.assert_awaited_once_with([], "db-session")
    mock_update.assert_awaited_once_with("user-id", [], "db-session")
