"""Plain data types returned by the stories domain. No ORM objects: crud maps
rows into these, and callers (higher domains, routers) build on them."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from api.domains.news.types import NewsEntryItem, NewsEntryTagItem
from infrastructure.models.news import ClassificationStatus


class StoryUpdateItem(BaseModel):
    """A story update with its articles, for the feed (`GET /news`).
    `headline` is NULL when the update has no headline of its own yet."""

    id: str
    headline: str | None
    tag: NewsEntryTagItem
    entries: list[NewsEntryItem]


class NewsEntryGroupingInfo(BaseModel):
    id: str
    title: str
    summary: str | None
    ingested_at: datetime
    classification_status: ClassificationStatus
    tag_id: str | None


class EmbeddingTextItem(BaseModel):
    """What an article's story-matching embedding is built from."""

    id: str
    title: str
    summary: str | None


class PoolEntryItem(BaseModel):
    id: str
    embedding: list[float]


class MatchedStoryItem(BaseModel):
    id: str
    created_at: datetime
    article_count: int
    # The matched articles that are in this story.
    matched_entry_ids: list[str]


class MatchCandidateItem(BaseModel):
    """A story a new article matched, as the "same story?" check shows it."""

    story_id: str
    title: str | None
    # Its latest updates, newest first: each one's headline, or its newest
    # article's title when it has none.
    update_headlines: list[str]


class SplitUpdateItem(BaseModel):
    """One update of a story the oversized-story split replays (KER-291)."""

    id: str
    tag_id: str
    headline: str | None
    first_entry_at: datetime
    # Its newest article titles, newest first.
    article_titles: list[str]
    # The embeddings of its embedded articles.
    embeddings: list[list[float]]


class LatestStoryUpdateItem(BaseModel):
    id: str
    headline: str | None
    article_count: int


class StoryEntryDateItem(BaseModel):
    id: str
    date: datetime


class ContextUpdateItem(BaseModel):
    """An update as the assignment sees it: dates and titles cover only its
    earlier articles, not the new ones."""

    id: str
    headline: str | None
    first_entry_at: datetime
    latest_entry_at: datetime
    # Titles of the update's earlier articles (not the new ones), newest first.
    article_titles: list[str]


class ContextArticleItem(BaseModel):
    id: str
    title: str
    source_name: str
    date: datetime
    content: str | None
    tag_id: str | None
    story_update_id: str


class StoryAssignmentContextItem(BaseModel):
    story_id: str
    title: str | None
    # The story's updates that hold earlier articles, oldest first.
    updates: list[ContextUpdateItem]
    # The new articles, oldest first.
    articles: list[ContextArticleItem]


class StoryOverviewUpdateItem(BaseModel):
    id: str
    # The update's headline, or its newest article's title when it has none.
    headline: str
    first_entry_at: datetime


class StoryOverviewItem(BaseModel):
    story_id: str
    title: str | None
    # Every update of the story, oldest first.
    updates: list[StoryOverviewUpdateItem]


class OverviewStateItem(BaseModel):
    """What decides whether a story needs a new overview (KER-282)."""

    story_id: str
    update_count: int
    # The update count the overview was last written for, NULL if never.
    overview_update_count: int | None


class OverviewUpdateItem(BaseModel):
    headline: str | None
    first_entry_at: datetime
    # A few of its article titles, newest first; the prompt uses them when
    # the update has no headline.
    article_titles: list[str]


class OverviewContextItem(BaseModel):
    """Everything the story overview call needs for one story."""

    story_id: str
    title: str | None
    # When the title was last written; NULL for titles from before KER-283.
    title_updated_at: datetime | None
    tldr: str | None
    overview_update_count: int | None
    # Every update of the story, oldest first.
    updates: list[OverviewUpdateItem]


class StoryPageArticleItem(BaseModel):
    id: str
    title: str
    url: str
    date: datetime
    publisher: str
    is_paywalled: bool


class StoryPageUpdateItem(BaseModel):
    id: str
    tag_id: str
    tag_title: str
    headline: str | None
    summary: str | None
    summary_generated_at: datetime | None
    summary_failed_at: datetime | None
    first_entry_at: datetime
    latest_entry_at: datetime
    # Newest first.
    articles: list[StoryPageArticleItem]


class StoryPageItem(BaseModel):
    id: str
    title: str | None
    tldr: str | None = None
    # Oldest first.
    updates: list[StoryPageUpdateItem]


class StoryArticleRow(BaseModel):
    entry_id: str
    item_id: str
    title: str
    url: str
    date: datetime
    source_id: str
    source_name: str
    is_paywalled: bool
    headline: str | None
    tag_id: str
    tag_title: str


class RegionChipRow(BaseModel):
    id: str
    name: str


class StoryTextRow(BaseModel):
    item_id: str
    headline: str | None
    summary: str | None
    generated_at: datetime | None
    failed_at: datetime | None


class StoryBookmarkItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    story_id: str
    created_at: datetime
    seen_at: datetime


class SavedStoryItem(BaseModel):
    """One row of a reader's saved stories list."""

    id: str
    # The story's title, else its latest update's headline.
    title: str
    # The latest update's headline, else its newest article's title.
    latest_headline: str
    update_count: int
    latest_entry_at: datetime
    saved_at: datetime
    # An update of the story started after the reader last opened it.
    has_new_update: bool


class BreakingCandidateItem(BaseModel):
    """A story update waiting for its breaking verdict, as Claude sees it."""

    id: str
    story_title: str | None
    headline: str | None
    # Up to a few of the update's article titles, newest first.
    article_titles: list[str]
    # Headlines of the story's earlier updates, newest first. Empty for a
    # new story.
    earlier_headlines: list[str]


class ChatArticleFacts(BaseModel):
    """What story chat needs beyond the story page about one article."""

    has_text: bool
    embedding: list[float] | None


class StoryChatArticle(BaseModel):
    id: str
    title: str
    url: str
    date: datetime
    publisher: str
    is_paywalled: bool
    # Whether extracted article text exists to read.
    has_text: bool
    # Headline + RSS summary embedding, when the article has one.
    embedding: list[float] | None


class StoryChatUpdate(BaseModel):
    id: str
    headline: str
    summary: str | None
    first_entry_at: datetime
    # Newest first.
    article_ids: list[str]


class StoryChatContext(BaseModel):
    """Everything Keryx knows about one story, for story chat."""

    id: str
    title: str | None
    tldr: str | None
    topics: list[str]
    # Subject regions, most articles first.
    regions: list[str]
    # Oldest first.
    updates: list[StoryChatUpdate]
    # In update order, newest first within each update.
    articles: list[StoryChatArticle]
