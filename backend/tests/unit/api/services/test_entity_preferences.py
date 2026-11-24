"""Unit tests for api/services/entity_preferences.py. The CRUD and the
rankings refresh are mocked."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, call, patch

import pytest

from api.crud.entity_preferences import EntityPreferenceItem
from api.services.entity_preferences import (
    UnknownEntityError,
    clear_entity_rule,
    list_entity_rules,
    set_entity_rule,
)
from infrastructure.models.user import EntityRule

USER_ID = uuid.uuid4()
MODULE = "api.services.entity_preferences"
NOW = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
STORED = EntityPreferenceItem(
    entity_id="entity-1",
    entity_name="NATO",
    rule=EntityRule.MUTE,
    created_at=NOW,
    updated_at=NOW,
)


async def test_list_entity_rules_returns_the_crud_rows():
    with patch(
        f"{MODULE}.select_entity_preferences", AsyncMock(return_value=[STORED])
    ) as select:
        rules = await list_entity_rules(USER_ID, "db")

    assert rules == [STORED]
    select.assert_awaited_once_with(USER_ID, "db")


async def test_set_entity_rule_stores_the_rule_refreshes_then_returns_it():
    order = AsyncMock()
    order.exists.return_value = True
    order.select_one.return_value = STORED
    with (
        patch(f"{MODULE}.select_entity_exists", order.exists),
        patch(f"{MODULE}.upsert_entity_preference", order.upsert),
        patch(f"{MODULE}.refresh_rankings_after_settings_change", order.refresh),
        patch(f"{MODULE}.select_entity_preference", order.select_one),
    ):
        stored = await set_entity_rule(USER_ID, "entity-1", EntityRule.MUTE, "db")

    assert stored == STORED
    assert order.mock_calls == [
        call.exists("entity-1", "db"),
        call.upsert(USER_ID, "entity-1", EntityRule.MUTE, "db"),
        call.refresh(USER_ID, "db"),
        call.select_one(USER_ID, "entity-1", "db"),
    ]


async def test_set_entity_rule_rejects_an_unknown_entity_without_writing():
    with (
        patch(f"{MODULE}.select_entity_exists", AsyncMock(return_value=False)),
        patch(f"{MODULE}.upsert_entity_preference", AsyncMock()) as upsert,
        patch(
            f"{MODULE}.refresh_rankings_after_settings_change", AsyncMock()
        ) as refresh,
        pytest.raises(UnknownEntityError) as exc_info,
    ):
        await set_entity_rule(USER_ID, "missing", EntityRule.FOLLOW, "db")

    assert exc_info.value.entity_id == "missing"
    upsert.assert_not_awaited()
    refresh.assert_not_awaited()


async def test_clear_entity_rule_refreshes_rankings_when_a_rule_was_removed():
    with (
        patch(f"{MODULE}.select_entity_exists", AsyncMock(return_value=True)),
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
        patch(f"{MODULE}.select_entity_exists", AsyncMock(return_value=True)),
        patch(f"{MODULE}.delete_entity_preference", AsyncMock(return_value=False)),
        patch(
            f"{MODULE}.refresh_rankings_after_settings_change", AsyncMock()
        ) as refresh,
    ):
        removed = await clear_entity_rule(USER_ID, "entity-1", "db")

    assert removed is False
    refresh.assert_not_awaited()


async def test_clear_entity_rule_rejects_an_unknown_entity_without_writing():
    with (
        patch(f"{MODULE}.select_entity_exists", AsyncMock(return_value=False)),
        patch(f"{MODULE}.delete_entity_preference", AsyncMock()) as delete,
        pytest.raises(UnknownEntityError),
    ):
        await clear_entity_rule(USER_ID, "missing", "db")

    delete.assert_not_awaited()
