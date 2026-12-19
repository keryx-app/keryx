"""Unit tests for api/domains/chat/service/usage.py. The count query is
mocked."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from api.domains.chat.service.errors import ChatConversationTooLong, ChatLimitReached
from api.domains.chat.service.usage import check_chat_allowance
from api.platform.settings import get_chat_settings

NOW = datetime(2026, 12, 19, 15, 30, tzinfo=UTC)
USER = uuid.uuid4()


@pytest.fixture(autouse=True)
def _limits(monkeypatch):
    monkeypatch.setenv("CHAT_DAILY_MESSAGES", "30")
    monkeypatch.setenv("CHAT_MAX_TURNS", "10")
    get_chat_settings.cache_clear()
    yield
    get_chat_settings.cache_clear()


def _asked_today(count: int):
    return patch(
        "api.domains.chat.service.usage.count_chat_messages_since",
        AsyncMock(return_value=count),
    )


async def test_returns_the_questions_left_after_this_one():
    with _asked_today(4) as count:
        left = await check_chat_allowance(USER, 1, db=None, now=NOW)

    assert left == 25
    count.assert_awaited_once_with(USER, datetime(2026, 12, 19, tzinfo=UTC), None)


async def test_the_last_question_of_the_day_is_allowed():
    with _asked_today(29):
        assert await check_chat_allowance(USER, 3, db=None, now=NOW) == 0


async def test_refuses_once_the_daily_cap_is_used():
    with _asked_today(30), pytest.raises(ChatLimitReached) as refused:
        await check_chat_allowance(USER, 1, db=None, now=NOW)

    assert refused.value.resets_at == datetime(2026, 12, 20, tzinfo=UTC)
    assert refused.value.status_code == 429


async def test_refuses_a_conversation_past_the_turn_limit_without_counting():
    with _asked_today(0) as count, pytest.raises(ChatConversationTooLong) as refused:
        await check_chat_allowance(USER, 11, db=None, now=NOW)

    assert refused.value.status_code == 409
    count.assert_not_awaited()


async def test_the_tenth_question_of_a_conversation_is_allowed():
    with _asked_today(0):
        assert await check_chat_allowance(USER, 10, db=None, now=NOW) == 29


async def test_limits_come_from_settings(monkeypatch):
    monkeypatch.setenv("CHAT_DAILY_MESSAGES", "2")
    get_chat_settings.cache_clear()

    with _asked_today(2), pytest.raises(ChatLimitReached) as refused:
        await check_chat_allowance(USER, 1, db=None, now=NOW)

    assert refused.value.daily_limit == 2
