"""The "part of a bigger story" marker (KER-227, KER-232), shared by the
Briefing and All news. Pure functions, no I/O.

When an item's update belongs to a story with two or more updates, the item
carries a marker. Its title is the story's title, or its oldest update's
headline while it has none. It lists the MAX_EARLIER_UPDATES most recent
updates that started before this one, newest first, and `update_count`
counts every update, so the client can show "+N more". A single-update story
has no marker.
"""

from datetime import datetime

from pydantic import BaseModel

from api.crud.stories import StoryOverviewItem

MAX_EARLIER_UPDATES = 2


class StoryUpdateView(BaseModel):
    id: str
    headline: str
    date: datetime


class StoryMarkerView(BaseModel):
    id: str
    title: str
    update_count: int
    earlier_updates: list[StoryUpdateView]


def story_marker(
    update_id: str, overview: StoryOverviewItem | None
) -> StoryMarkerView | None:
    """See the module docstring."""
    if overview is None or len(overview.updates) < 2:
        return None
    current = next((u for u in overview.updates if u.id == update_id), None)
    if current is None:
        return None
    earlier = [
        u
        for u in overview.updates
        if u.id != update_id
        and (u.first_entry_at, u.id) < (current.first_entry_at, current.id)
    ]
    return StoryMarkerView(
        id=overview.story_id,
        title=overview.title or overview.updates[0].headline,
        update_count=len(overview.updates),
        earlier_updates=[
            StoryUpdateView(id=u.id, headline=u.headline, date=u.first_entry_at)
            for u in reversed(earlier[-MAX_EARLIER_UPDATES:])
        ],
    )
