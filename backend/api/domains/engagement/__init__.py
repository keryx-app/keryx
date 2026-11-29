"""Engagement: what readers do with articles -- news bookmarks, reader events
(article opens, story expands) and the entity interests learned from them.

Owned tables (only this domain writes them): `bookmarks`, `reader_events`,
`user_entity_signals`. Story bookmarks belong to stories (merges re-point them
in the same transaction).

Engagement imports only lower domains (`stories`, `news`, `users`,
`taxonomy`) through their public APIs, and `api.platform`.

Import from here or from `api.domains.engagement.types`, never from
`.service`, `.crud` or `.rules`.
"""

from api.domains.engagement.service.bookmarks import (
    add_bookmark,
    bookmarked_entry_ids,
    list_bookmarked_news_for_user,
    remove_bookmark,
)
from api.domains.engagement.service.entity_signals import (
    EntitySignalRun,
    learn_entity_signals_for_user,
    prepare_entity_signal_run,
    prune_entity_signals,
)
from api.domains.engagement.service.errors import (
    NewsEntryNotFoundError,
    StoryUpdateNotFoundError,
)
from api.domains.engagement.service.reader_events import (
    record_entry_open,
    record_story_expand,
)
from api.domains.engagement.types import (
    BookmarkItem,
    EntityOpenStatsRow,
)

__all__ = [
    "BookmarkItem",
    "EntityOpenStatsRow",
    "EntitySignalRun",
    "NewsEntryNotFoundError",
    "StoryUpdateNotFoundError",
    "add_bookmark",
    "bookmarked_entry_ids",
    "learn_entity_signals_for_user",
    "list_bookmarked_news_for_user",
    "prepare_entity_signal_run",
    "prune_entity_signals",
    "record_entry_open",
    "record_story_expand",
    "remove_bookmark",
]
