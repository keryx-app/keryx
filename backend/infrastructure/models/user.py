import enum
import uuid
from datetime import datetime
from uuid import uuid4

from fastapi_users_db_sqlalchemy import GUID, SQLAlchemyBaseUserTableUUID
from fastapi_users_db_sqlalchemy.access_token import SQLAlchemyBaseAccessTokenTableUUID
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.base import Base


class TagPreference(enum.StrEnum):
    """How a user wants a tag's news to appear in their feed.

    `normal` is the default and is represented by the *absence* of a
    `selected_tags` row -- only `muted` and `priority` are ever persisted
    (see api.crud.users.replace_user_tag_preferences).
    """

    MUTED = "muted"
    NORMAL = "normal"
    PRIORITY = "priority"


selected_tags = Table(
    "selected_tags",
    Base.metadata,
    Column("tag_id", String(36), ForeignKey("tags.id"), primary_key=True),
    Column("user_id", GUID, ForeignKey("users.id"), primary_key=True),
    Column(
        "preference",
        Enum(
            TagPreference,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        server_default=TagPreference.NORMAL.value,
    ),
)


class RegionPreference(enum.StrEnum):
    """How a user wants a region's news to appear in their feed, mirroring
    `TagPreference` but without a `muted` level -- regions only ever rank
    higher or lower, never hide anything. `normal` is the default and is
    represented by the *absence* of a `selected_regions` row, same
    convention as `selected_tags`.
    """

    FEWER = "fewer"
    NORMAL = "normal"
    PRIORITY = "priority"


selected_regions = Table(
    "selected_regions",
    Base.metadata,
    Column("region_id", String(36), ForeignKey("regions.id"), primary_key=True),
    Column("user_id", GUID, ForeignKey("users.id"), primary_key=True),
    Column(
        "preference",
        Enum(
            RegionPreference,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        server_default=RegionPreference.NORMAL.value,
    ),
)


class User(SQLAlchemyBaseUserTableUUID, Base):
    """Model representing an authenticated user.

    A user's per-tag feed preferences live in the `selected_tags` table
    (see api.crud.users), not on a relationship here: the default `normal`
    is the *absence* of a row, so an ORM collection would misrepresent it.
    """

    __tablename__ = "users"

    has_completed_onboarding: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    preferences_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AccessToken(SQLAlchemyBaseAccessTokenTableUUID, Base):
    """Model representing an authentication access token."""

    __tablename__ = "access_tokens"

    # overridden because the base class hardcodes a FK to "user.id",
    # but our User table is named "users"
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), nullable=False
    )


class Bookmark(Base):
    """A single user's saved-for-later marker on one news entry.

    At most one row per (user, news entry): the
    `uq_bookmarks_user_id_news_entry_id` unique constraint makes that a
    schema invariant, so bookmarking an already-saved entry again just
    confirms the existing row (see `insert_bookmark` in
    `api/crud/bookmarks.py`) rather than erroring or duplicating it. Both
    foreign keys are `ON DELETE CASCADE` -- deleting a user or a news entry
    removes their bookmarks. No ORM `relationship()` is declared here,
    matching the `selected_tags` style elsewhere in this package.
    """

    __tablename__ = "bookmarks"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "news_entry_id", name="uq_bookmarks_user_id_news_entry_id"
        ),
    )

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), nullable=False
    )
    news_entry_id = mapped_column(
        String(36),
        ForeignKey("news_entries.id", ondelete="cascade"),
        nullable=False,
    )
    created_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class UserFeedItem(Base):
    """One row per `(user_id, rank)`: the `rank`-th item (a `NewsGroup.id`
    or standalone `NewsEntryModel.id` -- same "item key" convention as
    `api.crud.news.select_all_news_feed_item_ids`) in a user's precomputed,
    ranked `/news` feed.
    """

    __tablename__ = "user_feed_items"

    user_id = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), primary_key=True
    )
    rank = mapped_column(Integer, primary_key=True)
    item_id = mapped_column(String(36), nullable=False)
    computed_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ReaderEventKind(enum.StrEnum):
    """What the reader did: opened an article or expanded a story."""

    OPEN = "open"
    EXPAND = "expand"


class ReaderEventSource(enum.StrEnum):
    """The surface the reader was on when the event happened."""

    FEED = "feed"
    BOOKMARKS = "bookmarks"
    BRIEFING = "briefing"
    TOP_STORIES = "top_stories"


class ReaderEvent(Base):
    """One reader event: a user opening an article or expanding a story.

    An `open` targets a news entry (`entry_id`, FK). An `expand` targets a
    story key (`item_id`, no FK): a `NewsGroup.id` or a standalone
    `NewsEntryModel.id`, the same convention as `user_feed_items.item_id`.
    `ck_reader_events_target_matches_kind` makes each kind set exactly its
    own target column.

    At most one row per (user, kind, target, UTC day of `occurred_at`): the
    `uq_reader_events_user_kind_target_day` expression index enforces it and
    the inserts in `api/crud/reader_events.py` use ON CONFLICT DO NOTHING,
    so the first event of the day, and its source, is the one kept. The
    daily `learn-entity-signals` job (KER-197) reads `open` rows via
    `ix_reader_events_user_id_kind_occurred_at`; `expand` rows are not read
    yet.

    `item_id` has no FK on purpose and can go stale: news groups are absorbed
    by `merge_news_groups` or deleted by `delete_news_groups_by_tag_id`
    (`api/crud/news_groups.py`), and a standalone entry's story key changes
    once it joins a group. Readers of expand events (KER-197) must resolve
    `item_id` tolerantly, as a group or an entry id and dropping misses, and
    must not assume it joins to `news_groups` or `user_feed_items`.
    """

    __tablename__ = "reader_events"
    __table_args__ = (
        CheckConstraint(
            "(kind = 'open' AND entry_id IS NOT NULL AND item_id IS NULL)"
            " OR (kind = 'expand' AND item_id IS NOT NULL AND entry_id IS NULL)",
            name="ck_reader_events_target_matches_kind",
        ),
        Index(
            "uq_reader_events_user_kind_target_day",
            "user_id",
            "kind",
            text("coalesce(entry_id, item_id)"),
            text("((occurred_at AT TIME ZONE 'UTC')::date)"),
            unique=True,
        ),
        Index(
            "ix_reader_events_user_id_kind_occurred_at",
            "user_id",
            "kind",
            "occurred_at",
        ),
    )

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), nullable=False
    )
    kind = mapped_column(
        Enum(
            ReaderEventKind,
            name="readereventkind",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    source = mapped_column(
        Enum(
            ReaderEventSource,
            name="readereventsource",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    entry_id = mapped_column(
        String(36),
        ForeignKey("news_entries.id", ondelete="cascade"),
        nullable=True,
    )
    item_id = mapped_column(String(36), nullable=True)
    occurred_at = mapped_column(DateTime(timezone=True), nullable=False)


class EntityRule(enum.StrEnum):
    """What a reader chose for an entity: `follow` it, see `less` of it, or
    `mute` it. Readers who chose nothing have no row."""

    FOLLOW = "follow"
    LESS = "less"
    MUTE = "mute"


class UserEntityPreference(Base):
    """A reader's explicit rule for one entity.

    At most one row per (user, entity): the composite primary key makes that
    a schema invariant, and `upsert_entity_preference` in
    `api/crud/entity_preferences.py` changes the rule in place, keeping
    `created_at` and bumping `updated_at`. Both foreign keys are
    `ON DELETE CASCADE`, so deleting a user or an entity removes their rows.
    `ix_user_entity_preferences_entity_id` keeps that entity cascade from
    scanning the table. No ORM `relationship()` is declared, matching the
    rest of this module.
    """

    __tablename__ = "user_entity_preferences"
    __table_args__ = (Index("ix_user_entity_preferences_entity_id", "entity_id"),)

    user_id = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), primary_key=True
    )
    entity_id = mapped_column(
        String(36), ForeignKey("entities.id", ondelete="cascade"), primary_key=True
    )
    rule = mapped_column(
        Enum(
            EntityRule,
            name="entityrule",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    created_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class UserEntitySignal(Base):
    """A learned, never-shown interest of a reader in one entity (KER-197).

    Written only by the daily `learn-entity-signals` Inngest job
    (`api/services/entity_signals.py`) from the articles the reader opened in
    the last 30 days; the weight rules live in
    `api/services/entity_signal_rules.py`. Each run replaces a reader's rows
    and then deletes every row with an older `computed_at`, so a reader with
    no opens in the window ends up with none. Scoring adds the weights,
    capped (`api/crud/news_scoring.py`).

    One row per (user, entity) via the composite primary key. Only positive
    weights are stored (`ck_user_entity_signals_weight_positive`). Both
    foreign keys cascade, and `ix_user_entity_signals_entity_id` keeps the
    entity cascade from scanning the table.
    """

    __tablename__ = "user_entity_signals"
    __table_args__ = (
        CheckConstraint("weight > 0", name="ck_user_entity_signals_weight_positive"),
        Index("ix_user_entity_signals_entity_id", "entity_id"),
    )

    user_id = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), primary_key=True
    )
    entity_id = mapped_column(
        String(36), ForeignKey("entities.id", ondelete="cascade"), primary_key=True
    )
    weight = mapped_column(Float, nullable=False)
    computed_at = mapped_column(DateTime(timezone=True), nullable=False)
