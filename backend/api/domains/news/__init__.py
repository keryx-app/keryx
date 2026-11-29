"""News: where articles come from and what they are -- news sources and feeds,
ingested entries, extracted article text, and each entry's tag, entities and
regions (set by the LLM tagger), plus the admin views over them (entry list,
feed stats, tagging health) and entity search ranked by coverage.

Owned tables (only this domain writes them): `news_sources`, `news_feeds`,
`news_entries`, `news_entry_tags`, `news_entry_entities`, `news_entry_regions`.

News imports only `api.domains.users`, `api.domains.taxonomy` and
`api.platform`. It reads `user_entity_preferences` (users) to attach a
reader's entity rules to entries. Story grouping, the ranked feed and Top
stories sit above it and are not imported here.

Import from here or from `api.domains.news.types`, never from `.service` or
`.crud`.
"""

from api.domains.news.service.entity_search import ENTITY_SEARCH_LIMIT, search_entities
from api.domains.news.service.entries import (
    IncompatibleFilterError,
    attach_entities_to_entries,
    count_entries_published_between,
    entry_exists,
    get_news_entries,
    list_news_entries_admin,
)
from api.domains.news.service.extraction import (
    TransientExtractionError,
    extract_content_for_entry,
)
from api.domains.news.service.feeds import (
    NewsFeedSortField,
    SortDirection,
    get_or_create_news_source,
    list_news_feeds,
    list_news_feeds_with_stats,
    register_news_feed,
    sync_news_source_is_paywalled,
)
from api.domains.news.service.ingestion import ingest_news_entries
from api.domains.news.service.tagging.pipeline import classify_and_tag_news_entries
from api.domains.news.service.tagging_health import (
    InvalidDateRangeError,
    get_tagging_health,
    unlink_tag_from_news_entries,
)
from api.domains.news.types import (
    EntitySearchItem,
    EntryEntityItem,
    NewsEntryItem,
    NewsEntryTagItem,
    NewsFeedItem,
    NewsFeedStatsItem,
    NewsFeedWithStatsItem,
    NewsItem,
    NewsSourceItem,
    TagDistributionItem,
)

__all__ = [
    "ENTITY_SEARCH_LIMIT",
    "EntitySearchItem",
    "EntryEntityItem",
    "IncompatibleFilterError",
    "InvalidDateRangeError",
    "NewsEntryItem",
    "NewsEntryTagItem",
    "NewsFeedItem",
    "NewsFeedSortField",
    "NewsFeedStatsItem",
    "NewsFeedWithStatsItem",
    "NewsItem",
    "NewsSourceItem",
    "SortDirection",
    "TagDistributionItem",
    "TransientExtractionError",
    "attach_entities_to_entries",
    "classify_and_tag_news_entries",
    "count_entries_published_between",
    "entry_exists",
    "extract_content_for_entry",
    "get_news_entries",
    "get_or_create_news_source",
    "get_tagging_health",
    "ingest_news_entries",
    "list_news_entries_admin",
    "list_news_feeds",
    "list_news_feeds_with_stats",
    "register_news_feed",
    "search_entities",
    "sync_news_source_is_paywalled",
    "unlink_tag_from_news_entries",
]
