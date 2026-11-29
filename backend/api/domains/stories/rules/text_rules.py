"""When a story update needs generated text (KER-185, KER-224). Pure
functions, no I/O.

The text lives on the story update (`story_updates.headline`/`summary`).

- An update needs text when it has no summary yet. A failed attempt blocks
  retries for RETRY_AFTER. A summary is written once: a new development
  becomes a new update with its own text, so there is no regeneration as
  more outlets cover the same one.
- An id that is no longer an update (it was merged away) needs no text.
"""

from datetime import datetime, timedelta

from api.domains.stories.types import StoryTextRow

RETRY_AFTER = timedelta(hours=1)


def needs_story_text(text: StoryTextRow | None, now: datetime) -> bool:
    """Whether the update's summary should be written. `now` must be
    timezone-aware (UTC), like the stored timestamps."""
    if text is None or text.summary is not None:
        return False
    return text.failed_at is None or now - text.failed_at >= RETRY_AFTER
