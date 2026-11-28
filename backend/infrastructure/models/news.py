import enum
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import mapped_column, relationship

from infrastructure.base import Base


class FeedType(enum.StrEnum):
    """Enum representing the type of feed."""

    RSS = "rss"


class ClassificationStatus(enum.StrEnum):
    """Outcome of the most recent LLM classification attempt for a news
    entry (see api.services.tagging.classify_and_tag_news_entries)."""

    PENDING = "pending"
    CLASSIFIED = "classified"
    UNCATEGORIZED = "uncategorized"
    FAILED = "failed"


news_entry_tags = Table(
    "news_entry_tags",
    Base.metadata,
    Column(
        "news_entry_id", String(36), ForeignKey("news_entries.id"), primary_key=True
    ),
    Column("tag_id", String(36), ForeignKey("tags.id"), primary_key=True, index=True),
)


news_entry_entities = Table(
    "news_entry_entities",
    Base.metadata,
    Column(
        "news_entry_id", String(36), ForeignKey("news_entries.id"), primary_key=True
    ),
    Column(
        "entity_id", String(36), ForeignKey("entities.id"), primary_key=True, index=True
    ),
)


class RegionKind(enum.StrEnum):
    """What a `Region` is. Only countries and alliances can carry a user
    preference or be tagged on a news entry; an area only groups countries
    (KER-149)."""

    COUNTRY = "country"  # Greece, Denmark, etc.
    ALLIANCE = "alliance"  # EU, NATO -- the institution itself
    AREA = "area"  # Europe, Africa -- grouping only


class RegionRole(enum.StrEnum):
    """How central a region is to one news entry: the story is about it
    (`subject`), a participant in it (`involved`), or incidental
    (`mentioned`)."""

    SUBJECT = "subject"
    INVOLVED = "involved"
    MENTIONED = "mentioned"


alliance_memberships = Table(
    "alliance_memberships",
    Base.metadata,
    Column("alliance_id", String(36), ForeignKey("regions.id"), primary_key=True),
    Column(
        "country_id", String(36), ForeignKey("regions.id"), primary_key=True, index=True
    ),
)


news_entry_regions = Table(
    "news_entry_regions",
    Base.metadata,
    Column(
        "news_entry_id", String(36), ForeignKey("news_entries.id"), primary_key=True
    ),
    Column(
        "region_id", String(36), ForeignKey("regions.id"), primary_key=True, index=True
    ),
    Column(
        "role",
        Enum(
            RegionRole,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    ),
)


class TagCategory(Base):
    """Model representing the category a tag belongs to (e.g. "sports")."""

    __tablename__ = "tag_categories"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name = mapped_column(String, nullable=False, unique=True)
    # relationship to the tags that belong to this category
    tags = relationship("Tag", back_populates="category")


class Tag(Base):
    """Model representing a tag used to label news entries (e.g. "football")."""

    __tablename__ = "tags"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title = mapped_column(String, nullable=False, unique=True)
    # the category that this tag belongs to
    category_id = mapped_column(ForeignKey("tag_categories.id"), nullable=False)
    category = relationship("TagCategory", back_populates="tags")
    # relationship to the news entries labeled with this tag
    news_entries = relationship(
        "NewsEntryModel", secondary=news_entry_tags, back_populates="tags"
    )


class Entity(Base):
    """Model representing a keyword (entity) extracted from news entries.

    Entities are shared across news entries via the `news_entry_entities`
    association table -- e.g. the entity "NATO" links every entry that
    mentions it. `name` uniqueness is enforced case-insensitively by the
    `uq_entities_lower_name` functional index (see migration
    `6152733c8130`), so "Man United" normalised to "Manchester United" can
    never land beside a lowercase "manchester united" as a separate row.
    """

    __tablename__ = "entities"
    __table_args__ = (
        Index("uq_entities_lower_name", text("lower(name)"), unique=True),
        # Serves the case-insensitive prefix search (`GET /entities?q=`); see
        # migration `a7c3e1f9d2b4`.
        Index("ix_entities_lower_name_pattern", text("lower(name) text_pattern_ops")),
    )

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name = mapped_column(String, nullable=False)
    created_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # relationship to the news entries this entity was extracted from
    news_entries = relationship(
        "NewsEntryModel", secondary=news_entry_entities, back_populates="entities"
    )


class Region(Base):
    """Model representing a country, an alliance like the EU or NATO, or an
    area like Europe.

    Countries and alliances are independent of each other (KER-149): a
    preference or a tag on one never reaches another, so an EU preference
    applies only to entries tagged "EU" (the EU itself acting), never to an
    entry tagged only "France".

    `parent_id` is a country's area (Europe, Africa, ...), used only to
    group countries for display; it is NULL for areas and alliances.
    Which countries belong to which alliance lives in
    `alliance_memberships`, again for display and context only -- scoring
    never reads either.
    """

    __tablename__ = "regions"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name = mapped_column(String, nullable=False, unique=True)
    kind = mapped_column(
        Enum(
            RegionKind,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    parent_id = mapped_column(ForeignKey("regions.id"), nullable=True)
    # relationship to the news entries tagged with this region
    news_entries = relationship(
        "NewsEntryModel", secondary=news_entry_regions, back_populates="regions"
    )


class NewsSource(Base):
    """Model representing a publisher (e.g. BBC, The New York Times) that one
    or more NewsFeed rows belong to."""

    __tablename__ = "news_sources"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name = mapped_column(String, nullable=False, unique=True)
    is_paywalled = mapped_column(Boolean, nullable=False, default=False)
    # relationship to the feeds published by this source
    news_feeds = relationship("NewsFeed", back_populates="news_source")


class NewsFeed(Base):
    """Model representing a news feed."""

    __tablename__ = "news_feeds"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name = mapped_column(String, nullable=False)
    feed_url = mapped_column(String, nullable=False)
    feed_type = mapped_column(Enum(FeedType), nullable=False, default=FeedType.RSS)
    # the publisher this feed belongs to
    news_source_id = mapped_column(ForeignKey("news_sources.id"), nullable=False)
    news_source = relationship("NewsSource", back_populates="news_feeds")
    # relationship to the news entries that belong to this feed
    news_entries = relationship("NewsEntryModel", back_populates="news_feed")


class Story(Base):
    """The arc readers follow (KER-217): one or more `StoryUpdate`s about the
    same underlying story.

    A tagged article starts as a story of its own, sharing its id with its
    one update. Story matching (`api.services.grouping`) joins matching
    articles of any tag into a story's latest update, and merges stories an
    article bridges, so a story can hold several updates. `last_activity_at`
    is its latest article's date. `title` is written once, when the
    story first holds two updates (`api.services.story_updates`); until then
    readers show the update's headline instead.
    """

    __tablename__ = "stories"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title = mapped_column(String, nullable=True)
    tag_id = mapped_column(ForeignKey("tags.id"), nullable=False, index=True)
    created_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Latest `date` of any article in the story; drives the activity window
    # story matching compares against.
    last_activity_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    updates = relationship("StoryUpdate", back_populates="story")


class StoryRedirect(Base):
    """Where a story went (KER-229): written when a story is merged into
    another or emptied because its articles moved to another, so an old
    `/stories/<id>` link can follow it. A story deleted with its tag has no
    redirect. Chains (A -> B, then B -> C) are followed on read."""

    __tablename__ = "story_redirects"

    story_id = mapped_column(String(36), primary_key=True)
    target_story_id = mapped_column(String(36), nullable=False, index=True)
    created_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class StoryUpdate(Base):
    """One development within a `Story`. Articles point to it through
    `NewsEntryModel.story_update_id`.

    Its id is the item key the feed, story candidates, the Briefing and
    reader events use. `headline` is written by grouping and update
    assignment, or by the story text step for an update that has none; while
    it's NULL the update's own article title stands in.
    """

    __tablename__ = "story_updates"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    story_id = mapped_column(
        ForeignKey("stories.id", ondelete="cascade"), nullable=False, index=True
    )
    story = relationship("Story", back_populates="updates")
    tag_id = mapped_column(ForeignKey("tags.id"), nullable=False, index=True)
    tag = relationship("Tag")
    headline = mapped_column(String, nullable=True)
    created_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Earliest and latest `date` of the update's articles.
    first_entry_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    latest_entry_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # 1-2 sentence summary for the Briefing and Top stories (KER-224),
    # written by `generate-story-texts` and shared by every reader. A failed
    # attempt sets `summary_failed_at` and is retried after an hour
    # (`api.services.story_text_rules`).
    summary = mapped_column(Text, nullable=True)
    summary_generated_at = mapped_column(DateTime(timezone=True), nullable=True)
    summary_failed_at = mapped_column(DateTime(timezone=True), nullable=True)


class NewsEntryModel(Base):
    """Model representing a news entry."""

    __tablename__ = "news_entries"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title = mapped_column(String, nullable=False)
    # The article's <link> -- its permalink. This is the dedup key: a feed
    # re-publishing an article (e.g. BBC bumping the `#N` fragment on its
    # <guid> after an edit) keeps the same <link>, so `insert_news_entries`
    # (api/crud/news.py) refreshes the existing row's title instead of
    # inserting a duplicate. Deduped verbatim -- no normalisation.
    url = mapped_column(String, nullable=False, unique=True)
    date = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    # timestamp this row was inserted into the database -- distinct from
    # `date`, which is the article's *published* date as reported by the
    # feed on first ingest (or the ingest time when the feed has no
    # <pubDate>). `date` is never updated afterwards, see
    # insert_news_entries in api/crud/news.py. Source-health "ingested in
    # the last 24h" stats use this column, not `date`.
    ingested_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    # The id the news source uses in its own system -- the raw <guid>, or
    # the <link> when the feed omits a guid. Kept for debugging but NOT
    # unique: BBC bumps a `#N` fragment on the guid every time an article is
    # edited, so one article has many external_ids. `url` is the dedup key.
    external_id = mapped_column(String, nullable=True)
    # relationship to the news feed that this entry belongs to
    news_feed_id = mapped_column(ForeignKey("news_feeds.id"), nullable=False)
    news_feed = relationship("NewsFeed", back_populates="news_entries")
    # relationship to the tags used to label this entry
    tags = relationship("Tag", secondary=news_entry_tags, back_populates="news_entries")
    # relationship to the entities (keywords) extracted from this entry
    entities = relationship(
        "Entity", secondary=news_entry_entities, back_populates="news_entries"
    )
    # relationship to the regions this entry has been tagged with
    regions = relationship(
        "Region", secondary=news_entry_regions, back_populates="news_entries"
    )
    # The story update this article belongs to (KER-217). NULL until
    # grouping has run for a tagged entry, and for untagged entries.
    story_update_id = mapped_column(
        ForeignKey("story_updates.id", ondelete="set null"), nullable=True, index=True
    )
    # outcome of the most recent LLM classification attempt
    classification_status = mapped_column(
        Enum(
            ClassificationStatus,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=ClassificationStatus.PENDING,
        server_default=ClassificationStatus.PENDING.value,
    )
    # identifier of the model that produced classification_status
    classification_model = mapped_column(String, nullable=True)
    # Best-effort extracted article body text
    content = mapped_column(Text, nullable=True)
    # Embedding vector for similarity-based grouping (api.services.grouping),
    # computed once an entry is CLASSIFIED. NULL until then.
    embedding = mapped_column(ARRAY(Float), nullable=True)

    @property
    def tag(self) -> Tag | None:
        """The entry's single tag, if the LLM classifier has assigned one.

        `tags` is a many-to-many relationship for schema flexibility, but
        `set_news_entry_tag` (`api.crud.tags`) enforces at most one tag per
        entry at write time, so `tags[0]` is always the entry's current tag.
        Callers must eager-load `tags` (e.g. via `selectinload`) before
        touching this property -- an unloaded relationship accessed here
        raises `MissingGreenlet`, since this runs synchronously against an
        async session.
        """
        return self.tags[0] if self.tags else None

    @property
    def is_paywalled(self) -> bool:
        """Whether this entry's source paywalls its content.

        Mirrors the `tag` property above: callers must eager-load
        `news_feed` and `news_feed.news_source` (e.g. via nested
        `selectinload`) before touching this property -- an unloaded
        relationship accessed here raises `MissingGreenlet`, since this
        runs synchronously against an async session.
        """
        return self.news_feed.news_source.is_paywalled


class StoryCandidate(Base):
    """One row per story update active in the last 72 h, the same item key
    as `user_feed_items` -- recomputed for every user at once on each ingest
    run by `api.services.story_candidates`.

    Since KER-226 every update is its own candidate (`candidate_id` is its
    own id) with its own `publisher_count`, `also_only` and entry date
    range; `importance` adds a boost from the story's other updates. The
    Briefing pool keeps one update per `story_id`. `tag_id` is the update's
    own tag. `story_update_id` has no foreign key: the table is rebuilt
    every run, like `UserFeedItem.story_update_id`."""

    __tablename__ = "story_candidates"

    story_update_id = mapped_column(String(36), primary_key=True)
    # The update's story. Nullable only for rows from before KER-226; every
    # ingest run rewrites the table.
    story_id = mapped_column(String(36), nullable=True)
    candidate_id = mapped_column(String(36), nullable=False, index=True)
    tag_id = mapped_column(ForeignKey("tags.id", ondelete="cascade"), nullable=False)
    publisher_count = mapped_column(Integer, nullable=False)
    importance = mapped_column(Float, nullable=False)
    also_only = mapped_column(Boolean, nullable=False)
    earliest_entry_at = mapped_column(DateTime(timezone=True), nullable=False)
    latest_entry_at = mapped_column(DateTime(timezone=True), nullable=False)
    computed_at = mapped_column(DateTime(timezone=True), nullable=False)


class TopStoryCandidateModel(Base):
    """The story candidates Top stories ranks from, one set per period
    (`day`, `week`, `month`), recomputed for every user at once on each
    ingest run by `api.services.top_stories.compute_top_story_candidates`.

    A period's set holds every story update with a tagged entry in its
    window, with the same columns as `StoryCandidate`. Updates of one story
    are merged into one candidate (the update with the most publishers
    represents it), within that window only."""

    __tablename__ = "top_story_candidates"

    period = mapped_column(String(8), primary_key=True)
    story_update_id = mapped_column(String(36), primary_key=True)
    story_id = mapped_column(String(36), nullable=True)
    candidate_id = mapped_column(String(36), nullable=False)
    tag_id = mapped_column(ForeignKey("tags.id", ondelete="cascade"), nullable=False)
    publisher_count = mapped_column(Integer, nullable=False)
    importance = mapped_column(Float, nullable=False)
    also_only = mapped_column(Boolean, nullable=False)
    earliest_entry_at = mapped_column(DateTime(timezone=True), nullable=False)
    latest_entry_at = mapped_column(DateTime(timezone=True), nullable=False)
    computed_at = mapped_column(DateTime(timezone=True), nullable=False)
