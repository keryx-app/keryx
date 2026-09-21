"""Business logic for the news summary digest: window sizing, topic
candidate ranking, generation orchestration, and staleness detection.
"""

import enum
import logging
import uuid
from datetime import UTC, datetime, timedelta

import inngest
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.summaries import (
    SummaryCandidateItem,
    SummaryItem,
    count_new_candidate_groups,
    count_new_candidate_standalone_entries,
    insert_summary,
    select_group_candidates,
    select_latest_summary,
    select_pending_summary,
    select_standalone_entry_candidates,
)
from api.crud.users import (
    select_muted_tag_ids,
    select_user_by_id,
    update_user_last_seen_at,
)
from api.inngest.client import get_inngest_client
from infrastructure.models.summary import SummaryStatus

logger = logging.getLogger(__name__)

_MAX_SUMMARY_TOPICS = 6
"""Upper bound on how many topic paragraphs a single summary can contain --
see this constant's rationale in the design doc's "Topic selection"
section."""

_STALE_NEW_CONTENT_THRESHOLD = 3
"""How many newly-qualifying stories (published after the summary's
window_end) it takes before the summary is considered stale for having
missed real news, rather than just being old."""

_STALE_AGE = timedelta(hours=6)
"""Backstop staleness age: past this, a summary no longer reads as "what I
missed" even if nothing new technically qualifies."""

_SEVEN_DAYS = timedelta(days=7)
_TWELVE_HOURS = timedelta(hours=12)


def compute_summary_window(
    last_seen_at: datetime | None, now: datetime
) -> tuple[datetime, datetime]:
    """The [window_start, window_end] a summary should cover.

    `window_end` is always `now`. `window_start` is never later than
    `now - 12h` (so a too-frequent request still gets a reasonable amount
    of content) and never earlier than `now - 7d` (so a lapsed user's
    summary never reaches for month-old news); between those two bounds it
    tracks `last_seen_at` exactly. `last_seen_at=None` (never generated a
    summary before) is treated the same as "further back than 7 days ago".
    """
    seven_days_ago = now - _SEVEN_DAYS
    twelve_hours_ago = now - _TWELVE_HOURS
    floor = max(last_seen_at or seven_days_ago, seven_days_ago)
    return min(twelve_hours_ago, floor), now


def _rank_and_dedupe_candidates(
    candidates: list[SummaryCandidateItem],
) -> list[SummaryCandidateItem]:
    """Ranks by source count descending, then recency descending, keeping
    only the top-ranked candidate per tag -- guarantees at most one topic
    per tag, matching the target one-paragraph-per-tag digest format."""
    ranked = sorted(
        candidates, key=lambda c: (-c.source_count, -c.most_recent_date.timestamp())
    )
    seen_tag_ids: set[str] = set()
    deduped: list[SummaryCandidateItem] = []
    for candidate in ranked:
        if candidate.tag_id in seen_tag_ids:
            continue
        seen_tag_ids.add(candidate.tag_id)
        deduped.append(candidate)
    return deduped[:_MAX_SUMMARY_TOPICS]


async def select_ranked_topic_candidates(
    user_id: uuid.UUID,
    window_start: datetime,
    window_end: datetime,
    db: AsyncSession,
) -> list[SummaryCandidateItem]:
    """The final, ranked, deduped, capped list of topics a summary for
    `user_id` should cover in [window_start, window_end]."""
    muted_tag_ids = await select_muted_tag_ids(user_id, db)
    groups = await select_group_candidates(muted_tag_ids, window_start, window_end, db)
    standalone = await select_standalone_entry_candidates(
        muted_tag_ids, window_start, window_end, db
    )
    return _rank_and_dedupe_candidates(groups + standalone)


async def trigger_summary_generation(
    user_id: uuid.UUID, db: AsyncSession
) -> SummaryItem:
    """Starts generating a summary for `user_id`, or returns the existing
    one if generation is already in flight -- covers both "Generate" and
    "Regenerate" in the UI, which are the same action from here.

    Reads `User.last_seen_at` *before* overwriting it with `now` -- the
    window formula needs the value from the user's previous summary
    request, and writing first would make every request collapse to the
    12h floor.
    """
    existing_pending = await select_pending_summary(user_id, db)
    if existing_pending is not None:
        return existing_pending

    user = await select_user_by_id(user_id, db)
    now = datetime.now(UTC)
    window_start, window_end = compute_summary_window(
        user.last_seen_at if user is not None else None, now
    )

    candidates = await select_ranked_topic_candidates(
        user_id, window_start, window_end, db
    )

    summary = await insert_summary(user_id, window_start, window_end, db)
    await update_user_last_seen_at(user_id, now, db)

    try:
        await get_inngest_client().send(
            inngest.Event(
                name="summary/requested",
                data={
                    "summary_id": summary.id,
                    "user_id": str(user_id),
                    "topics": [
                        {"tag_id": candidate.tag_id, "entry_ids": candidate.entry_ids}
                        for candidate in candidates
                    ],
                },
            )
        )
    except Exception:
        logger.exception(
            "Failed to send summary/requested event for summary %s; it will "
            "remain pending",
            summary.id,
        )

    return summary


class StaleReason(enum.StrEnum):
    """Why a completed summary no longer accurately reflects "since your
    last visit". Computed fresh on every GET /summaries/latest call, never
    persisted."""

    NEW_CONTENT = "new_content"
    AGE = "age"
    PREFERENCES_CHANGED = "preferences_changed"


def _is_stale_from_age(completed_at: datetime, now: datetime) -> bool:
    return now - completed_at > _STALE_AGE


def _is_stale_from_preferences(
    preferences_updated_at: datetime | None, created_at: datetime
) -> bool:
    return preferences_updated_at is not None and preferences_updated_at > created_at


async def get_latest_summary_with_staleness(
    user_id: uuid.UUID, db: AsyncSession
) -> tuple[SummaryItem | None, list[StaleReason]]:
    summary = await select_latest_summary(user_id, db)
    if summary is None or summary.status != SummaryStatus.COMPLETED:
        return summary, []

    reasons: list[StaleReason] = []
    muted_tag_ids = await select_muted_tag_ids(user_id, db)
    new_groups = await count_new_candidate_groups(muted_tag_ids, summary.window_end, db)
    new_standalone = await count_new_candidate_standalone_entries(
        muted_tag_ids, summary.window_end, db
    )
    if new_groups + new_standalone >= _STALE_NEW_CONTENT_THRESHOLD:
        reasons.append(StaleReason.NEW_CONTENT)
    if summary.completed_at is not None and _is_stale_from_age(
        summary.completed_at, datetime.now(UTC)
    ):
        reasons.append(StaleReason.AGE)
    user = await select_user_by_id(user_id, db)
    if user is not None and _is_stale_from_preferences(
        user.preferences_updated_at, summary.created_at
    ):
        reasons.append(StaleReason.PREFERENCES_CHANGED)

    return summary, reasons
