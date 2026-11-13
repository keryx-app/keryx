"""Per-reader Briefings (KER-176).

A briefing has one lifecycle timestamp, `opened_at`. A *draft*
(`opened_at IS NULL`, at most one per user, enforced by a partial unique
index) is rebuilt freely in the background. Once opened it never changes,
except when the reader changes their settings. `api.services.briefings` owns
the rules.
"""

import enum
from uuid import uuid4

from fastapi_users_db_sqlalchemy import GUID
from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import mapped_column

from infrastructure.base import Base


class BriefingTier(enum.StrEnum):
    LEAD = "lead"
    TOPICS = "topics"
    WORLD = "world"
    ALSO = "also"
    NONE = "none"


class UserBriefing(Base):
    __tablename__ = "user_briefings"
    __table_args__ = (
        Index(
            "uq_user_briefings_one_draft_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("opened_at IS NULL"),
        ),
    )

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), nullable=False, index=True
    )
    window_start = mapped_column(DateTime(timezone=True), nullable=False)
    window_end = mapped_column(DateTime(timezone=True), nullable=False)
    computed_at = mapped_column(DateTime(timezone=True), nullable=False)
    opened_at = mapped_column(DateTime(timezone=True), nullable=True)


class UserBriefingItem(Base):
    """One selected candidate of a briefing. `tier = none` rows are the top
    unpicked candidates, kept only for replay (KER-181)."""

    __tablename__ = "user_briefing_items"

    briefing_id = mapped_column(
        String(36),
        ForeignKey("user_briefings.id", ondelete="cascade"),
        primary_key=True,
    )
    candidate_id = mapped_column(String(36), primary_key=True)
    merged_item_ids = mapped_column(ARRAY(String(36)), nullable=False)
    tier = mapped_column(
        Enum(
            BriefingTier,
            name="briefingtier",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    position = mapped_column(Integer, nullable=True)
    affinity = mapped_column(Float, nullable=False)
    importance = mapped_column(Float, nullable=False)
    publisher_count = mapped_column(Integer, nullable=False)
    matched = mapped_column(JSONB, nullable=False)
    why = mapped_column(Text, nullable=True)
    is_new = mapped_column(Boolean, nullable=False)


class StoryText(Base):
    """Generated headline and summary for one story (KER-185), shared by
    every reader. Keyed by the representative item id
    (`story_candidates.candidate_id`), which is a group id or an entry id,
    so it has no foreign key. A row without a headline is a first attempt
    that failed. `publisher_count` is the count when the text was written,
    used by the doubling rule in `api.services.story_text_rules`."""

    __tablename__ = "story_texts"

    item_id = mapped_column(String(36), primary_key=True)
    headline = mapped_column(Text, nullable=True)
    summary = mapped_column(Text, nullable=True)
    publisher_count = mapped_column(Integer, nullable=True)
    generated_at = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at = mapped_column(DateTime(timezone=True), nullable=True)
