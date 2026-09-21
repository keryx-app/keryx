"""Business logic for the news summary digest: window sizing, topic
candidate ranking, generation orchestration, and staleness detection.
"""

import logging
from datetime import datetime, timedelta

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
