"""When a Briefing story needs generated text, and when its item shows a
spinner (KER-185). Pure functions, no I/O.

- Only lead, topics and world items get text. "Also" items never do.
- A story needs text when it has none, or when its publisher count has at
  least doubled since the text was written. A failed attempt blocks
  retries for RETRY_AFTER.
- `summary_pending` is true while a text-tier item has no text and no
  attempt has failed. After a failure it stays false, so the client never
  spins forever. The item then shows the story's title.
"""

from datetime import datetime, timedelta

from api.crud.story_texts import StoryTextRow
from infrastructure.models.briefing import BriefingTier

TEXT_TIERS = frozenset({BriefingTier.LEAD, BriefingTier.TOPICS, BriefingTier.WORLD})

RETRY_AFTER = timedelta(hours=1)


def needs_story_text(
    publisher_count: int, text: StoryTextRow | None, now: datetime
) -> bool:
    """Whether the story's text should be (re)generated.

    `publisher_count` is the number of distinct publishers across the story and
    everything merged into it, the same measure stored with the text, so the
    doubling rule compares like with like. `now` must be timezone-aware (UTC),
    like the stored timestamps.
    """
    if text is None:
        return True
    if text.failed_at is not None and now - text.failed_at < RETRY_AFTER:
        return False
    if text.headline is None or text.publisher_count is None:
        return True
    return publisher_count >= 2 * text.publisher_count


def is_summary_pending(tier: BriefingTier, text: StoryTextRow | None) -> bool:
    if tier not in TEXT_TIERS:
        return False
    if text is None:
        return True
    return text.headline is None and text.failed_at is None
