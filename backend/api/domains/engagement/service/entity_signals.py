"""Learns each reader's entity interests from the articles they open
(KER-197), for the daily `learn-entity-signals` Inngest job.

A run has three parts, each its own Inngest step:

1. `prepare_entity_signal_run` fixes the run time and the window, counts the
   articles published in it (up to the run time, so articles arriving
   mid-run don't skew the counts), and lists the readers with at least one open in
   it. Readers without opens are skipped.
2. `learn_entity_signals_for_user` counts the reader's opens per entity in
   SQL, applies the rules in `api.domains.engagement.rules`, and replaces
   the reader's `user_entity_signals` rows, stamped with the run time.
3. `prune_entity_signals` deletes every row older than the run time: rows of
   readers with no opens in the window, or whose step failed.

Muted and "less" entities are not filtered here. Scoring skips them
(`api/domains/ranking/crud/scoring.py`), so a rule change takes effect on the next feed
rebuild instead of the next run. The signal is never shown to the reader.
"""

import uuid
from datetime import datetime, timedelta

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.engagement.crud.entity_signals import (
    delete_entity_signals_computed_before,
    replace_user_entity_signals,
)
from api.domains.engagement.crud.reader_events import (
    count_opened_entries_since,
    select_entity_open_stats,
    select_user_ids_with_opens_since,
)
from api.domains.engagement.rules import WINDOW_DAYS, weights_from_open_stats
from api.domains.news.service.entries import count_entries_published_between


class EntitySignalRun(BaseModel):
    """What every step of one run shares. JSON-serialisable, since Inngest
    memoises step results."""

    computed_at: datetime
    since: datetime
    total_articles: int
    user_ids: list[uuid.UUID]


async def prepare_entity_signal_run(now: datetime, db: AsyncSession) -> EntitySignalRun:
    since = now - timedelta(days=WINDOW_DAYS)
    return EntitySignalRun(
        computed_at=now,
        since=since,
        total_articles=await count_entries_published_between(since, now, db),
        user_ids=await select_user_ids_with_opens_since(since, db),
    )


async def learn_entity_signals_for_user(
    user_id: uuid.UUID, run: EntitySignalRun, db: AsyncSession
) -> int:
    """Replaces the reader's signals with this run's. Returns how many
    entities got a weight."""
    total_opens = await count_opened_entries_since(user_id, run.since, db)
    stats = await select_entity_open_stats(user_id, run.since, run.computed_at, db)
    weights = weights_from_open_stats(stats, total_opens, run.total_articles)
    await replace_user_entity_signals(user_id, weights, run.computed_at, db)
    return len(weights)


async def prune_entity_signals(run: EntitySignalRun, db: AsyncSession) -> int:
    """Deletes every signal row older than this run. Returns how many."""
    return await delete_entity_signals_computed_before(run.computed_at, db)
