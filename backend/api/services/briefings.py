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

Reading (KER-177): `get_current_briefing` rebuilds a missing or stale draft
(computed before the last ingest run) in the request, then returns the draft
if it has at least MIN_DRAFT_ITEMS shown items, or else the current briefing
with `new_count` = the draft's shown items. A reader who never opened one
gets the draft regardless. `open_briefing` takes the same row lock as a
rebuild and sets `opened_at` once.

Story text (KER-179): rebuilds don't ask for text themselves. The ingest
stage asks once for every active reader, and the login, settings and
GET paths ask for their one reader, via
`api.services.story_texts.request_story_texts`.

Known limitation: `story_candidates` covers only the last 72 h, so rebuilding
a current briefing whose window is older only sees what's still in it.
"""

import logging
import uuid
from datetime import UTC, datetime

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.bookmarks import select_bookmarked_entry_ids_for_entries
from api.crud.briefing_articles import select_story_articles, select_subject_regions
from api.crud.briefing_scores import (
    select_candidate_entry_affinities,
    select_candidate_item_ids_with_entities,
    select_entry_match_facts,
)
from api.crud.briefings import (
    BriefingItemRow,
    BriefingRow,
    lock_briefing,
    lock_or_create_draft,
    replace_briefing_items,
    select_draft_briefing,
    select_latest_opened_briefing,
    select_opened_briefing_before,
    select_shown_briefing_items,
    update_briefing_opened_at,
)
from api.crud.entity_preferences import select_muted_entity_ids
from api.crud.stories import select_story_overviews
from api.crud.story_candidates import (
    select_latest_candidates_computed_at,
    select_story_candidates,
)
from api.crud.story_texts import select_story_texts
from api.crud.user_feed import count_user_feed_items_excluding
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
from api.services.briefing_view import BriefingItemView, assemble_briefing_items
from api.services.news import refresh_feed_cache_for_user
from api.services.story_texts import request_story_texts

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
    muted_items = await select_candidate_item_ids_with_entities(
        await select_muted_entity_ids(user_id, db), db
    )
    shown = (
        [
            ShownItem(
                merged_item_ids=frozenset(item.merged_item_ids),
            )
            for item in await select_shown_briefing_items(previous.id, db)
        ]
        if previous is not None
        else []
    )
    pool = build_pool(
        groups,
        best,
        matches,
        muted,
        shown,
        window_start,
        window_end,
        muted_item_ids=muted_items,
    )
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
    """After new news or a login: the reader's feed, then their draft. A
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
    """After a tag, region, entity or mute change (and onboarding), synchronously:
    the feed, the draft and the current briefing, so the new settings show
    straight away. A briefing failure is logged and never fails the request.
    Then asks for text for any new stories (`api.services.story_texts`)."""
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
    await request_story_texts([user_id], db)


MIN_DRAFT_ITEMS = 3


class BriefingNotFoundError(Exception):
    def __init__(self, briefing_id: str):
        super().__init__(f"Briefing {briefing_id} not found")


class CurrentBriefing(BaseModel):
    briefing: BriefingRow
    items: list[BriefingItemView]
    new_count: int
    remaining_count: int


async def _ensure_fresh_draft(
    user_id: uuid.UUID, db: AsyncSession, now: datetime
) -> None:
    """Rebuilds the draft if it's missing or older than the last ingest run.
    This covers readers the ingest step skips as inactive. A failure is
    logged, and the caller carries on with whatever exists."""
    draft = await select_draft_briefing(user_id, db)
    last_run = await select_latest_candidates_computed_at(db)
    if draft is not None and (last_run is None or draft.computed_at >= last_run):
        return
    try:
        await rebuild_briefing_draft(user_id, db, now)
    except Exception:
        await db.rollback()
        logger.exception("Failed to rebuild the briefing draft for user %s", user_id)
        return
    await request_story_texts([user_id], db, now)


async def _hydrate(
    user_id: uuid.UUID,
    briefing: BriefingRow,
    items: list[BriefingItemRow],
    since: datetime | None,
    new_count: int,
    db: AsyncSession,
) -> CurrentBriefing:
    item_ids = [item_id for item in items for item_id in item.merged_item_ids]
    articles = await select_story_articles(item_ids, db)
    entry_ids = [article.entry_id for article in articles]
    regions = await select_subject_regions(entry_ids, db)
    bookmarked = await select_bookmarked_entry_ids_for_entries(user_id, entry_ids, db)
    candidate_ids = [item.candidate_id for item in items]
    texts = await select_story_texts(candidate_ids, db)
    stories = await select_story_overviews(candidate_ids, db)
    return CurrentBriefing(
        briefing=briefing,
        items=assemble_briefing_items(
            items, articles, regions, bookmarked, since, texts, stories
        ),
        new_count=new_count,
        remaining_count=await count_user_feed_items_excluding(user_id, item_ids, db),
    )


async def get_current_briefing(
    user_id: uuid.UUID, db: AsyncSession, now: datetime | None = None
) -> CurrentBriefing | None:
    """The briefing to show. See the module docstring. `None` only when the
    reader has neither a draft nor an opened briefing, which means the
    rebuild just failed."""
    now = now or datetime.now(UTC)
    await _ensure_fresh_draft(user_id, db, now)
    draft = await select_draft_briefing(user_id, db)
    current = await select_latest_opened_briefing(user_id, db)
    draft_items = (
        await select_shown_briefing_items(draft.id, db) if draft is not None else []
    )

    if draft is not None and (len(draft_items) >= MIN_DRAFT_ITEMS or current is None):
        since = current.opened_at if current is not None else None
        return await _hydrate(user_id, draft, draft_items, since, 0, db)
    if current is None:
        return None
    previous = await select_opened_briefing_before(user_id, current.opened_at, db)
    return await _hydrate(
        user_id,
        current,
        await select_shown_briefing_items(current.id, db),
        previous.opened_at if previous is not None else None,
        len(draft_items),
        db,
    )


async def open_briefing(
    user_id: uuid.UUID,
    briefing_id: str,
    db: AsyncSession,
    now: datetime | None = None,
) -> BriefingRow:
    """Marks the briefing opened, making it the reader's current one.
    Idempotent: an opened briefing keeps its first `opened_at`. Takes the
    same row lock as a draft rebuild, so the two never interleave."""
    briefing = await lock_briefing(briefing_id, db)
    if briefing is None or briefing.user_id != user_id:
        await db.rollback()
        raise BriefingNotFoundError(briefing_id)
    if briefing.opened_at is not None:
        await db.rollback()
        return briefing
    return await update_briefing_opened_at(briefing_id, now or datetime.now(UTC), db)
