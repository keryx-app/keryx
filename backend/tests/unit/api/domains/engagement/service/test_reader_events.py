"""Unit tests for `record_entry_open` / `record_story_expand`
(api/domains/engagement/service/reader_events.py).

The service owns two rules the crud layer doesn't: 404 an unknown target,
and stamp the event with the current UTC time (which decides the day the
once-a-day rule uses). The crud layer is mocked here; its real DB behaviour
is covered by `tests/integration/api/domains/engagement/crud/test_reader_events.py`.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from api.domains.engagement.service.errors import (
    NewsEntryNotFoundError,
    StoryUpdateNotFoundError,
)
from api.domains.engagement.service.reader_events import (
    record_entry_open,
    record_story_expand,
)
from infrastructure.models.user import ReaderEventSource

ENTRY_ID = "entry-1"
ITEM_ID = "story-1"
USER_ID = "user-1"


async def test_record_entry_open_raises_not_found_when_entry_missing():
    with (
        patch(
            "api.domains.engagement.service.reader_events.entry_exists",
            AsyncMock(return_value=False),
        ),
        patch(
            "api.domains.engagement.service.reader_events.insert_entry_open",
            AsyncMock(),
        ) as insert_mock,
        pytest.raises(NewsEntryNotFoundError),
    ):
        await record_entry_open(USER_ID, ENTRY_ID, ReaderEventSource.FEED, "db")
    insert_mock.assert_not_awaited()


async def test_record_entry_open_inserts_with_the_current_utc_time():
    before = datetime.now(UTC)
    with (
        patch(
            "api.domains.engagement.service.reader_events.entry_exists",
            AsyncMock(return_value=True),
        ),
        patch(
            "api.domains.engagement.service.reader_events.insert_entry_open",
            AsyncMock(),
        ) as insert_mock,
    ):
        await record_entry_open(USER_ID, ENTRY_ID, ReaderEventSource.FEED, "db")
    after = datetime.now(UTC)

    user_id, entry_id, source, occurred_at, db = insert_mock.await_args.args
    assert (user_id, entry_id, source, db) == (
        USER_ID,
        ENTRY_ID,
        ReaderEventSource.FEED,
        "db",
    )
    assert occurred_at.tzinfo is UTC
    assert before <= occurred_at <= after


async def test_record_story_expand_raises_not_found_when_story_missing():
    with (
        patch(
            "api.domains.engagement.service.reader_events.update_exists",
            AsyncMock(return_value=False),
        ),
        patch(
            "api.domains.engagement.service.reader_events.insert_story_expand",
            AsyncMock(),
        ) as insert_mock,
        pytest.raises(StoryUpdateNotFoundError),
    ):
        await record_story_expand(USER_ID, ITEM_ID, ReaderEventSource.BRIEFING, "db")
    insert_mock.assert_not_awaited()


async def test_record_story_expand_inserts_with_the_current_utc_time():
    before = datetime.now(UTC)
    with (
        patch(
            "api.domains.engagement.service.reader_events.update_exists",
            AsyncMock(return_value=True),
        ),
        patch(
            "api.domains.engagement.service.reader_events.insert_story_expand",
            AsyncMock(),
        ) as insert_mock,
    ):
        await record_story_expand(USER_ID, ITEM_ID, ReaderEventSource.BRIEFING, "db")
    after = datetime.now(UTC)

    user_id, item_id, source, occurred_at, db = insert_mock.await_args.args
    assert (user_id, item_id, source, db) == (
        USER_ID,
        ITEM_ID,
        ReaderEventSource.BRIEFING,
        "db",
    )
    assert occurred_at.tzinfo is UTC
    assert before <= occurred_at <= after


def test_not_found_errors_carry_the_id_in_their_message():
    assert str(NewsEntryNotFoundError("e1")) == "News entry not found: e1"
    assert str(StoryUpdateNotFoundError("s1")) == "Story not found: s1"
