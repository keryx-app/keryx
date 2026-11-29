"""Unit tests for api/domains/engagement/service/entity_signals.py. The crud layer is
mocked;
the weight rules have their own tests (test_entity_signal_rules.py) and the
SQL is covered by the integration tests."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from api.domains.engagement.service.entity_signals import (
    EntitySignalRun,
    learn_entity_signals_for_user,
    prepare_entity_signal_run,
    prune_entity_signals,
)
from api.domains.engagement.types import EntityOpenStatsRow

NOW = datetime(2026, 11, 25, 3, 0, tzinfo=UTC)
USER = uuid.UUID("00000000-0000-0000-0000-000000000001")
RUN = EntitySignalRun(
    computed_at=NOW,
    since=NOW - timedelta(days=30),
    total_articles=1000,
    user_ids=[USER],
)


async def test_prepare_looks_back_thirty_days():
    with (
        patch(
            "api.domains.engagement.service.entity_signals.count_entries_published_between",
            AsyncMock(return_value=1000),
        ) as count,
        patch(
            "api.domains.engagement.service.entity_signals.select_user_ids_with_opens_since",
            AsyncMock(return_value=[USER]),
        ) as users,
    ):
        run = await prepare_entity_signal_run(NOW, "db")

    assert run == RUN
    count.assert_awaited_once_with(NOW - timedelta(days=30), NOW, "db")
    users.assert_awaited_once_with(NOW - timedelta(days=30), "db")


async def test_learn_stores_the_weights_of_entities_that_qualify():
    first = RUN.since + timedelta(days=1)
    stats = [
        EntityOpenStatsRow(
            entity_id="nato",
            opened_entries=5,
            stories=3,
            first_opened_at=first,
            last_opened_at=first + timedelta(days=15),
            published_entries=10,
        ),
        EntityOpenStatsRow(
            entity_id="one-story",
            opened_entries=5,
            stories=1,
            first_opened_at=first,
            last_opened_at=first + timedelta(days=15),
            published_entries=10,
        ),
    ]
    with (
        patch(
            "api.domains.engagement.service.entity_signals.count_opened_entries_since",
            AsyncMock(return_value=20),
        ),
        patch(
            "api.domains.engagement.service.entity_signals.select_entity_open_stats",
            AsyncMock(return_value=stats),
        ) as select_stats,
        patch(
            "api.domains.engagement.service.entity_signals.replace_user_entity_signals",
            AsyncMock(),
        ) as replace,
    ):
        stored = await learn_entity_signals_for_user(USER, RUN, "db")

    assert stored == 1
    select_stats.assert_awaited_once_with(USER, RUN.since, NOW, "db")
    user_id, weights, computed_at, db = replace.await_args.args
    assert (user_id, computed_at, db) == (USER, NOW, "db")
    assert list(weights) == ["nato"]
    assert 0.0 < weights["nato"] <= 0.15


async def test_learn_clears_a_reader_with_nothing_that_qualifies():
    with (
        patch(
            "api.domains.engagement.service.entity_signals.count_opened_entries_since",
            AsyncMock(return_value=2),
        ),
        patch(
            "api.domains.engagement.service.entity_signals.select_entity_open_stats",
            AsyncMock(return_value=[]),
        ),
        patch(
            "api.domains.engagement.service.entity_signals.replace_user_entity_signals",
            AsyncMock(),
        ) as replace,
    ):
        stored = await learn_entity_signals_for_user(USER, RUN, "db")

    assert stored == 0
    replace.assert_awaited_once_with(USER, {}, NOW, "db")


async def test_prune_deletes_rows_older_than_this_run():
    with patch(
        "api.domains.engagement.service.entity_signals.delete_entity_signals_computed_before",
        AsyncMock(return_value=4),
    ) as delete:
        assert await prune_entity_signals(RUN, "db") == 4

    delete.assert_awaited_once_with(NOW, "db")
