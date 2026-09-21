"""Business logic for the news summary digest: window sizing, topic
candidate ranking, generation orchestration, and staleness detection.
"""

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.summaries import (
    SummaryCandidateItem,
    select_group_candidates,
    select_standalone_entry_candidates,
)
from api.crud.users import select_muted_tag_ids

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
