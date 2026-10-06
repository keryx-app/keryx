import enum
import uuid
from datetime import datetime
from uuid import uuid4

from fastapi_users_db_sqlalchemy import GUID, SQLAlchemyBaseUserTableUUID
from fastapi_users_db_sqlalchemy.access_token import SQLAlchemyBaseAccessTokenTableUUID
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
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


class VoteType(enum.StrEnum):
    """Whether a user liked (`upvote`) or disliked (`downvote`) a news entry."""

    UPVOTE = "upvote"
    DOWNVOTE = "downvote"


class Vote(Base):
    """A single user's up/down vote on one news entry.

    At most one row per (user, news entry): the
    `uq_votes_user_id_news_entry_id` unique constraint makes that a schema
    invariant, so a user changing their mind updates `vote_type` on the
    existing row rather than inserting a second one. Both foreign keys are
    `ON DELETE CASCADE` -- deleting a user or a news entry removes their
    votes. No ORM `relationship()` is declared here, matching the
    `selected_tags` / `news_entry_entities` style elsewhere in this package.
    """

    __tablename__ = "votes"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "news_entry_id", name="uq_votes_user_id_news_entry_id"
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
    vote_type = mapped_column(
        Enum(
            VoteType,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    created_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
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
    matching the `Vote` / `selected_tags` style elsewhere in this package.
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
