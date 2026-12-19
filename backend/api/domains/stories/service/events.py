"""The SSE channels the stories domain publishes on, and their event types.

- `top_stories_events` (`top-stories:events`, KER-236) carries
  `top_stories.updated` when updates get summaries or stories get a new
  TLDR or title. Streamed by `GET /top-stories/subscribe`. One channel for
  everyone: summaries and the candidate sets are shared, so the client just
  refetches.
- `story_events(id)` (`story:{id}:events`, KER-233) carries a story's
  `story.updated`. Streamed by `GET /stories/{id}/subscribe`. It's per
  story, not per reader: a story's text is the same for everyone.
"""

from api.platform.pubsub import EventChannel

TOP_STORIES_UPDATED = "top_stories.updated"
STORY_UPDATED = "story.updated"

top_stories_events = EventChannel("top-stories:events")


def story_events(story_id: str) -> EventChannel:
    return EventChannel(f"story:{story_id}:events")
