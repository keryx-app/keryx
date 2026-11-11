"""The Briefing lifecycle (KER-176).

A briefing has one timestamp, `opened_at`. Each reader has at most one
*draft* (`opened_at IS NULL`), rebuilt freely. Their *current* briefing (the
most recently opened) never changes while they read it, except when they
change their settings, which rebuilds it in place with its original window.

Rebuilding a draft: lock the draft row (created if missing), work out the
window from the reader's latest open, build the pool
(api.services.briefing_pool), select tiers
(api.services.briefing_selection) and replace the items, all in one
transaction. The row lock means KER-177's open endpoint, which takes the
same lock, can't interleave with a rebuild.

Known limitation: `story_candidates` covers only the last 72 h, so rebuilding
a current briefing whose window is older only sees what's still in it.
"""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.briefing_scores import (
    select_candidate_entry_affinities,
    select_entry_match_facts,
)
from api.crud.briefings import (
    BriefingItemRow,
    BriefingRow,
    lock_briefing,
    lock_or_create_draft,
    replace_briefing_items,
    select_latest_opened_briefing,
    select_opened_briefing_before,
    select_shown_briefing_items,
)
from api.crud.story_candidates import select_story_candidates
from api.crud.users import select_muted_tag_ids
from api.services.briefing_pool import (
    ShownItem,
    best_entries,
    build_pool,
    compute_draft_window_start,
    group_candidates,
    to_briefing_items,
)
from api.services.briefing_selection import select_briefing
from api.services.news import refresh_feed_cache_for_user

logger = logging.getLogger(__name__)


async def _compute_items(
    user_id: uuid.UUID,
    window_start: datetime,
    window_end: datetime,
    previous: BriefingRow | None,
    db: AsyncSession,
) -> list[BriefingItemRow]:
    groups = group_candidates(await select_story_candidates(db))
    best = best_entries(groups, await select_candidate_entry_affinities(user_id, db))
    matches = await select_entry_match_facts(
        [entry.entry_id for entry in best.values()], user_id, db
    )
    muted = set(await select_muted_tag_ids(user_id, db))
    shown = (
        [
            ShownItem(
                merged_item_ids=frozenset(item.merged_item_ids),
                publisher_count=item.publisher_count,
            )
            for item in await select_shown_briefing_items(previous.id, db)
        ]
        if previous is not None
        else []
    )
    pool = build_pool(groups, best, matches, muted, shown, window_start, window_end)
    selected = select_briefing([candidate.score for candidate in pool])
    return to_briefing_items(pool, selected)


async def rebuild_briefing_draft(
    user_id: uuid.UUID, db: AsyncSession, now: datetime | None = None
) -> None:
    """Rebuilds (or creates) the reader's draft. Never touches an opened
    briefing: the lock only ever selects the row with `opened_at IS NULL`."""
    now = now or datetime.now(UTC)
    draft = await lock_or_create_draft(user_id, now, db)
    current = await select_latest_opened_briefing(user_id, db)
    window_start = compute_draft_window_start(
        current.opened_at if current is not None else None, now
    )
    items = await _compute_items(user_id, window_start, now, current, db)
    await replace_briefing_items(draft.id, window_start, now, now, items, db)


async def rebuild_current_briefing(
    user_id: uuid.UUID, db: AsyncSession, now: datetime | None = None
) -> None:
    """Rebuilds the reader's current briefing in place, keeping its window
    and `opened_at`. Only called after a settings change. Does nothing if
    they never opened one."""
    now = now or datetime.now(UTC)
    latest = await select_latest_opened_briefing(user_id, db)
    if latest is None:
        return
    current = await lock_briefing(latest.id, db)
    if current is None or current.opened_at is None:
        await db.rollback()
        return
    previous = await select_opened_briefing_before(user_id, current.opened_at, db)
    items = await _compute_items(
        user_id, current.window_start, current.window_end, previous, db
    )
    await replace_briefing_items(
        current.id, current.window_start, current.window_end, now, items, db
    )


async def refresh_reader_rankings(user_id: uuid.UUID, db: AsyncSession) -> None:
    """After new news or a vote: the reader's feed, then their draft. A
    briefing failure is logged and never fails the feed refresh."""
    await refresh_feed_cache_for_user(user_id, db)
    try:
        await rebuild_briefing_draft(user_id, db)
    except Exception:
        await db.rollback()
        logger.exception("Failed to rebuild the briefing draft for user %s", user_id)


async def refresh_rankings_after_settings_change(
    user_id: uuid.UUID, db: AsyncSession
) -> None:
    """After a tag, region or mute change (and onboarding), synchronously:
    the feed, the draft and the current briefing, so the new settings show
    straight away. A briefing failure is logged and never fails the request."""
    await refresh_feed_cache_for_user(user_id, db)
    # Current first, so the draft's "already shown" exclusion sees what the
    # settings change just put in the current briefing. Each in its own try so
    # one failing doesn't skip the other.
    try:
        await rebuild_current_briefing(user_id, db)
    except Exception:
        await db.rollback()
        logger.exception("Failed to rebuild the current briefing for user %s", user_id)
    try:
        await rebuild_briefing_draft(user_id, db)
    except Exception:
        await db.rollback()
        logger.exception("Failed to rebuild the briefing draft for user %s", user_id)
