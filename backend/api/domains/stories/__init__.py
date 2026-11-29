"""Stories: grouping articles into stories and their updates, the update
headlines and summaries, story markers, the story page, and readers' saved
stories.

Owned tables (only this domain writes them): `stories`, `story_updates`,
`story_bookmarks`, plus two columns of `news_entries` (owned by news) that are
grouping state: `story_update_id` and `embedding`. Story bookmarks live here,
not in engagement, because merging stories re-points them in the same
transaction (their foreign key cascades on delete).

Stories imports only `api.domains.news`, `api.domains.users`,
`api.domains.taxonomy` and `api.platform`. When it needs something from a
higher domain (a reader's news bookmarks on the story page) the caller passes
it in (`get_story_page(..., bookmarked_entry_ids=...)`). Ranking (which
updates are top, the reader's score) sits above it.

Import from here or from `api.domains.stories.types`, never from `.service`,
`.crud` or `.rules`.
"""

from api.domains.stories.service.bookmarks import (
    StoryNotFoundError,
    list_saved_stories_for_user,
    mark_saved_story_seen,
    save_story,
    unsave_story,
)
from api.domains.stories.service.grouping import (
    CandidatePool,
    GroupTitle,
    generate_group_title,
    group_news_entry,
    load_candidate_pool,
)
from api.domains.stories.service.markers import (
    MAX_EARLIER_UPDATES,
    StoryMarkerView,
    StoryUpdateView,
    story_marker,
)
from api.domains.stories.service.pages import (
    StoryPage,
    StoryPageArticle,
    StoryPageChip,
    StoryPageUpdate,
    assemble_story_page,
    get_story_page,
)
from api.domains.stories.service.resplit import (
    MAX_ARTICLES_PER_CALL,
    RESPLIT_EVENT,
    RESPLIT_WINDOW_DAYS,
    find_stories_to_resplit,
    replay_batches,
    resplit_story,
)
from api.domains.stories.service.texts import (
    STORIES_SELECTED_EVENT,
    STORY_UPDATED,
    TOP_STORIES_UPDATED,
    GeneratedStoryText,
    build_story_prompt,
    generate_story_text,
    notify_story_texts_ready,
    record_story_text,
    story_texts_event,
    updates_needing_text,
    write_story_texts,
)
from api.domains.stories.service.updates import (
    assign_story_updates,
    decide_story_updates,
    find_stories_to_assign,
)
from api.domains.stories.service.view import (
    MAX_PUBLISHER_NAMES,
    MAX_REGION_CHIPS,
    ArticleView,
    MatchedView,
    RegionChip,
    TagChip,
    publisher_names,
    region_chips,
    representative_article,
    tag_chips,
    update_exists,
)
from api.domains.stories.types import (
    ContextArticleItem,
    ContextUpdateItem,
    LatestStoryUpdateItem,
    MatchedStoryItem,
    NewsEntryGroupingInfo,
    PoolEntryItem,
    RegionChipRow,
    SavedStoryItem,
    StoryArticleRow,
    StoryAssignmentContextItem,
    StoryBookmarkItem,
    StoryEntryDateItem,
    StoryOverviewItem,
    StoryOverviewUpdateItem,
    StoryPageArticleItem,
    StoryPageItem,
    StoryPageUpdateItem,
    StoryTextRow,
    StoryUpdateItem,
)

__all__ = [
    "ArticleView",
    "CandidatePool",
    "ContextArticleItem",
    "ContextUpdateItem",
    "GeneratedStoryText",
    "GroupTitle",
    "LatestStoryUpdateItem",
    "MAX_ARTICLES_PER_CALL",
    "MAX_EARLIER_UPDATES",
    "MAX_PUBLISHER_NAMES",
    "MAX_REGION_CHIPS",
    "MatchedStoryItem",
    "MatchedView",
    "NewsEntryGroupingInfo",
    "PoolEntryItem",
    "RESPLIT_EVENT",
    "RESPLIT_WINDOW_DAYS",
    "RegionChip",
    "RegionChipRow",
    "STORIES_SELECTED_EVENT",
    "STORY_UPDATED",
    "SavedStoryItem",
    "StoryArticleRow",
    "StoryAssignmentContextItem",
    "StoryBookmarkItem",
    "StoryEntryDateItem",
    "StoryMarkerView",
    "StoryNotFoundError",
    "StoryOverviewItem",
    "StoryOverviewUpdateItem",
    "StoryPage",
    "StoryPageArticle",
    "StoryPageArticleItem",
    "StoryPageChip",
    "StoryPageItem",
    "StoryPageUpdate",
    "StoryPageUpdateItem",
    "StoryTextRow",
    "StoryUpdateItem",
    "StoryUpdateView",
    "TOP_STORIES_UPDATED",
    "TagChip",
    "assemble_story_page",
    "assign_story_updates",
    "build_story_prompt",
    "decide_story_updates",
    "find_stories_to_assign",
    "find_stories_to_resplit",
    "generate_group_title",
    "generate_story_text",
    "get_story_page",
    "group_news_entry",
    "list_saved_stories_for_user",
    "load_candidate_pool",
    "mark_saved_story_seen",
    "notify_story_texts_ready",
    "publisher_names",
    "record_story_text",
    "region_chips",
    "replay_batches",
    "representative_article",
    "resplit_story",
    "save_story",
    "story_marker",
    "story_texts_event",
    "tag_chips",
    "unsave_story",
    "update_exists",
    "updates_needing_text",
    "write_story_texts",
]
