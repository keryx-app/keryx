"""Unit tests for api/services/entity_preferences.py. The CRUD and the
rankings refresh are mocked."""

import uuid
from unittest.mock import AsyncMock, call, patch

from api.services.entity_preferences import clear_entity_rule, set_entity_rule
from infrastructure.models.user import EntityRule

USER_ID = uuid.uuid4()
MODULE = "api.services.entity_preferences"


async def test_set_entity_rule_stores_the_rule_then_refreshes_rankings():
    order = AsyncMock()
    with (
        patch(f"{MODULE}.upsert_entity_preference", order.upsert),
        patch(f"{MODULE}.refresh_rankings_after_settings_change", order.refresh),
    ):
        await set_entity_rule(USER_ID, "entity-1", EntityRule.MUTE, "db")

    assert order.mock_calls == [
        call.upsert(USER_ID, "entity-1", EntityRule.MUTE, "db"),
        call.refresh(USER_ID, "db"),
    ]


async def test_clear_entity_rule_refreshes_rankings_when_a_rule_was_removed():
    with (
        patch(
            f"{MODULE}.delete_entity_preference", AsyncMock(return_value=True)
        ) as delete,
        patch(
            f"{MODULE}.refresh_rankings_after_settings_change", AsyncMock()
        ) as refresh,
    ):
        removed = await clear_entity_rule(USER_ID, "entity-1", "db")

    assert removed is True
    delete.assert_awaited_once_with(USER_ID, "entity-1", "db")
    refresh.assert_awaited_once_with(USER_ID, "db")


async def test_clear_entity_rule_skips_the_refresh_when_there_was_no_rule():
    with (
        patch(f"{MODULE}.delete_entity_preference", AsyncMock(return_value=False)),
        patch(
            f"{MODULE}.refresh_rankings_after_settings_change", AsyncMock()
        ) as refresh,
    ):
        removed = await clear_entity_rule(USER_ID, "entity-1", "db")

    assert removed is False
    refresh.assert_not_awaited()
