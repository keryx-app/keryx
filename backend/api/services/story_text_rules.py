"""When a Briefing story needs generated text, and when its item shows a
spinner (KER-185, KER-224). Pure functions, no I/O.

The text lives on the story update (`story_updates.headline`/`summary`).

- Only lead, topics and world items get text. "Also" items never do.
- A story needs text when its update has no summary yet. A failed attempt
  blocks retries for RETRY_AFTER. A summary is written once: a new
  development becomes a new update with its own text, so there is no
  regeneration as more outlets cover the same one.
- An id that is no longer an update (it was merged away) needs no text.
- `summary_pending` is true while a text-tier item's update has no summary
  and no attempt has failed. After a failure it stays false, so the client
  never spins forever. The item then shows its headline or title alone.
"""

from datetime import datetime, timedelta

from api.crud.story_texts import StoryTextRow
from infrastructure.models.briefing import BriefingTier

TEXT_TIERS = frozenset({BriefingTier.LEAD, BriefingTier.TOPICS, BriefingTier.WORLD})

RETRY_AFTER = timedelta(hours=1)


def needs_story_text(text: StoryTextRow | None, now: datetime) -> bool:
    """Whether the update's summary should be written. `now` must be
    timezone-aware (UTC), like the stored timestamps."""
    if text is None or text.summary is not None:
        return False
    return text.failed_at is None or now - text.failed_at >= RETRY_AFTER


def is_summary_pending(tier: BriefingTier, text: StoryTextRow | None) -> bool:
    if tier not in TEXT_TIERS or text is None:
        return False
    return text.summary is None and text.failed_at is None
