"""Unit tests for when the /users/me endpoints rebuild the reader's feed
(api/routers/users_me/api.py). The users domain can't import news, so the
router calls `refresh_after_settings_change` after a successful change, and
only then. The domain calls are mocked; the full round trip is covered by
tests/integration/api/routers/test_users*.py.

`api.routers.users_me.api` imports `api.dependencies` -> `api.auth` and
`api.platform.database`, which build their settings at import time, so the
required variables are set before the import.
"""

import os

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("TOKEN_SECRET", "test")

import uuid  # noqa: E402
from types import SimpleNamespace  # noqa: E402
from unittest.mock import AsyncMock, Mock, call, patch  # noqa: E402

import pytest  # noqa: E402
from fastapi import HTTPException  # noqa: E402

from api.domains.users.service.entity_preferences import UnknownEntityError
from api.domains.users.service.region_preferences import UnknownRegionsError
from api.domains.users.service.users import UnknownTagsError
from api.domains.users.types import (  # noqa: E402
    FeedSettingsItem,
    FeedSettingsUpdateItem,
)
from api.routers.users_me import api  # noqa: E402
from api.routers.users_me.schemas import (  # noqa: E402
    EntityRuleIn,
    FeedSettingsIn,
    RegionPreferencesIn,
    TagPreferencesIn,
)
from infrastructure.models.user import EntityRule  # noqa: E402

MODULE = "api.routers.users_me.api"
USER = SimpleNamespace(id=uuid.uuid4())
DB = "db"


@pytest.fixture
def refresh():
    with patch(f"{MODULE}.refresh_after_settings_change", AsyncMock()) as mock:
        yield mock


async def test_update_my_tags_refreshes_after_saving():
    calls = Mock()
    calls.set_tag_preferences = AsyncMock(return_value=[])
    calls.refresh = AsyncMock()
    with (
        patch(f"{MODULE}.set_tag_preferences", calls.set_tag_preferences),
        patch(f"{MODULE}.refresh_after_settings_change", calls.refresh),
    ):
        await api.update_my_tags(TagPreferencesIn(preferences=[]), USER, DB)

    assert calls.mock_calls == [
        call.set_tag_preferences(USER.id, [], DB),
        call.refresh(USER.id, DB),
    ]


async def test_update_my_tags_does_not_refresh_on_invalid_tags(refresh):
    with (
        patch(
            f"{MODULE}.set_tag_preferences",
            AsyncMock(side_effect=UnknownTagsError({"nope"})),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await api.update_my_tags(TagPreferencesIn(preferences=[]), USER, DB)

    assert exc_info.value.status_code == 400
    refresh.assert_not_awaited()


async def test_update_my_regions_refreshes_after_saving(refresh):
    with patch(f"{MODULE}.set_region_preferences", AsyncMock(return_value=[])):
        await api.update_my_regions(RegionPreferencesIn(preferences=[]), USER, DB)

    refresh.assert_awaited_once_with(USER.id, DB)


async def test_update_my_regions_does_not_refresh_on_invalid_regions(refresh):
    with (
        patch(
            f"{MODULE}.set_region_preferences",
            AsyncMock(side_effect=UnknownRegionsError({"nope"})),
        ),
        pytest.raises(HTTPException),
    ):
        await api.update_my_regions(RegionPreferencesIn(preferences=[]), USER, DB)

    refresh.assert_not_awaited()


async def test_update_my_entity_does_not_refresh_for_an_unknown_entity(refresh):
    with (
        patch(
            f"{MODULE}.set_entity_rule",
            AsyncMock(side_effect=UnknownEntityError("missing")),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await api.update_my_entity(
            "missing", EntityRuleIn(rule=EntityRule.MUTE), USER, DB
        )

    assert exc_info.value.status_code == 404
    refresh.assert_not_awaited()


async def test_delete_my_entity_refreshes_when_a_rule_was_removed(refresh):
    with patch(f"{MODULE}.clear_entity_rule", AsyncMock(return_value=True)):
        await api.delete_my_entity("entity-1", USER, DB)

    refresh.assert_awaited_once_with(USER.id, DB)


async def test_delete_my_entity_skips_the_refresh_when_there_was_no_rule(refresh):
    with patch(f"{MODULE}.clear_entity_rule", AsyncMock(return_value=False)):
        await api.delete_my_entity("entity-1", USER, DB)

    refresh.assert_not_awaited()


async def test_complete_my_onboarding_sets_the_flag_then_refreshes():
    calls = Mock()
    calls.complete_onboarding = AsyncMock()
    calls.refresh = AsyncMock()
    with (
        patch(f"{MODULE}.complete_onboarding", calls.complete_onboarding),
        patch(f"{MODULE}.refresh_after_settings_change", calls.refresh),
    ):
        await api.complete_my_onboarding(USER, DB)

    assert calls.mock_calls == [
        call.complete_onboarding(USER.id, DB),
        call.refresh(USER.id, DB),
    ]


async def test_update_my_feed_settings_saves_without_a_feed_rebuild(refresh):
    saved = FeedSettingsUpdateItem(
        settings=FeedSettingsItem(hide_paywalled=True, include_breaking_news=True),
        changes_ranking=False,
    )
    with patch(f"{MODULE}.set_feed_settings", AsyncMock(return_value=saved)) as save:
        result = await api.update_my_feed_settings(
            FeedSettingsIn(hide_paywalled=True), USER, DB
        )

    save.assert_awaited_once_with(
        USER.id, DB, hide_paywalled=True, include_breaking_news=None
    )
    refresh.assert_not_awaited()
    assert result.hide_paywalled is True


async def test_update_my_feed_settings_rebuilds_the_feed_when_ranking_changes():
    saved = FeedSettingsUpdateItem(
        settings=FeedSettingsItem(hide_paywalled=False, include_breaking_news=False),
        changes_ranking=True,
    )
    calls = Mock()
    calls.save = AsyncMock(return_value=saved)
    calls.refresh = AsyncMock()
    with (
        patch(f"{MODULE}.set_feed_settings", calls.save),
        patch(f"{MODULE}.refresh_after_settings_change", calls.refresh),
    ):
        result = await api.update_my_feed_settings(
            FeedSettingsIn(include_breaking_news=False), USER, DB
        )

    assert calls.mock_calls == [
        call.save(USER.id, DB, hide_paywalled=None, include_breaking_news=False),
        call.refresh(USER.id, DB),
    ]
    assert result.include_breaking_news is False
