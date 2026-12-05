"""Plain data types returned by the news domain. No ORM objects: crud maps rows
into these, and callers (higher domains, routers) build on them."""

from datetime import datetime

from pydantic import BaseModel

from api.domains.taxonomy.types import TagCategoryItem
from infrastructure.models.news import ClassificationStatus, FeedType
from infrastructure.models.user import EntityRule


class EntryEntityItem(BaseModel):
    """An entity linked to a news entry, with the reader's rule for it
    (None when they set none)."""

    id: str
    name: str
    rule: EntityRule | None


class EntitySearchItem(BaseModel):
    """An entity matched by a name search, with how many news entries it is
    linked to."""

    id: str
    name: str
    article_count: int


class NewsItem(BaseModel):
    title: str
    link: str
    pub_date: datetime
    external_id: str
    summary: str | None = None


class NewsFeedItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    name: str
    feed_url: str
    feed_type: FeedType


class NewsSourceItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    name: str
    is_paywalled: bool


class NewsFeedStatsItem(BaseModel):
    total_ingested: int
    ingested_last_24h: int


class NewsFeedWithStatsItem(NewsFeedItem):
    stats: NewsFeedStatsItem


class NewsEntryTagItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    title: str
    category: TagCategoryItem


class NewsEntryItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    title: str
    url: str
    date: datetime
    external_id: str | None
    news_feed: NewsFeedItem
    # Whether this entry's feed belongs to a paywalled source. Defaults to
    # False for the same reason `classification_status` below does --
    # `tests/unit/api/domains/news/service/test_tagging.py` and
    # `tests/unit/api/domains/newsletters/service/test_summaries.py` construct
    # `NewsEntryItem`
    # directly without it. Every real construction path goes through
    # `.model_validate()` against the ORM object, whose `is_paywalled`
    # property requires `news_feed`/`news_feed.news_source` to be
    # eager-loaded (see `NewsEntryModel.is_paywalled`), so the default
    # never masks a real value there.
    is_paywalled: bool = False
    tag: NewsEntryTagItem | None = None
    # Defaults to PENDING (matching the column's own DB default) rather
    # than being required, since `tests/unit/api/domains/news/service/test_tagging.py`
    # constructs `NewsEntryItem` directly without it (see that file's
    # `make_entry` helper) -- a required field would break that existing
    # test. Every real construction path (`select_news_entries_by_ids` and
    # `select_news_entries_filtered` below) goes through `.model_validate()`
    # against the ORM object, which always has this column populated, so
    # the default never actually masks a real value here -- it only keeps
    # pre-existing hand-built test fixtures working.
    classification_status: ClassificationStatus = ClassificationStatus.PENDING
    # Whether the requesting user has bookmarked this entry
    bookmarked: bool = False
    # Extracted article body text (api.domains.news.service.extraction),
    content: str | None = None
    # The entry's entities with the requesting reader's rule for each, set
    # by `api.domains.ranking.service.feed.attach_entities_to_entries`. Deliberately NOT
    # called `entities`: `NewsEntryModel.entities` is a lazy ORM
    # relationship, and `model_validate(orm_obj)` would read it under that
    # name, triggering a lazy load that fails in an async session.
    # `NewsEntryOut.entities` (api/routers/news/schemas.py) reads this field.
    entities_with_rules: list[EntryEntityItem] = []


class TagDistributionItem(BaseModel):
    tag_id: str
    tag_title: str
    category_id: str
    category_name: str
    count: int
    tag_percentage: float = 0.0
