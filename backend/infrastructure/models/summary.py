import enum
from uuid import uuid4

from fastapi_users_db_sqlalchemy import GUID
from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    func,
)
from sqlalchemy.orm import mapped_column, relationship

from infrastructure.base import Base


class SummaryStatus(enum.StrEnum):
    """Outcome of a summary generation attempt (see
    api.services.summaries.generate_summary_content)."""

    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class SummaryKind(enum.StrEnum):
    """Why a summary was generated. `on_demand` summaries are the reader's
    "catch up" card and count toward their plan quota; `newsletter`
    summaries are written for a scheduled email and are invisible to both
    (see docs/superpowers/specs/2026-11-08-newsletter-design.md)."""

    ON_DEMAND = "on_demand"
    NEWSLETTER = "newsletter"


summary_topic_entries = Table(
    "summary_topic_entries",
    Base.metadata,
    Column(
        "summary_topic_id",
        String(36),
        ForeignKey("summary_topics.id", ondelete="cascade"),
        primary_key=True,
    ),
    Column(
        "news_entry_id",
        String(36),
        ForeignKey("news_entries.id", ondelete="cascade"),
        primary_key=True,
    ),
)


class Summary(Base):
    """A single generate/regenerate attempt of a user's "catch up" news
    digest. Every trigger inserts a new row -- summaries are kept as
    history, never overwritten (see
    docs/superpowers/specs/2026-09-20-news-summary-digest-design.md) -- so
    "the current summary" for a user is simply their most recent
    `on_demand` row by `created_at`. `newsletter` rows are the content of
    scheduled newsletter emails and never surface as the current summary.
    """

    __tablename__ = "summaries"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), nullable=False, index=True
    )
    status = mapped_column(
        Enum(
            SummaryStatus,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=SummaryStatus.PENDING,
        server_default=SummaryStatus.PENDING.value,
    )
    kind = mapped_column(
        Enum(
            SummaryKind,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=SummaryKind.ON_DEMAND,
        server_default=SummaryKind.ON_DEMAND.value,
    )
    window_start = mapped_column(DateTime(timezone=True), nullable=False)
    window_end = mapped_column(DateTime(timezone=True), nullable=False)
    # Identifier of the LLM model that produced this summary's topics, set
    # once generation completes. NULL while PENDING or if it FAILED before
    # a model call was ever made.
    model = mapped_column(String, nullable=True)
    # Failure message, set only when status=FAILED.
    error = mapped_column(Text, nullable=True)
    created_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at = mapped_column(DateTime(timezone=True), nullable=True)

    topics = relationship(
        "SummaryTopic", back_populates="summary", order_by="SummaryTopic.position"
    )


class SummaryTopic(Base):
    """One tag's paragraph within a `Summary` -- e.g. the "MOTORSPORT"
    section of the digest. `entries` records exactly which articles backed
    this paragraph (the "N sources" count), deliberately one-directional
    (no back-reference added to `NewsEntryModel`): nothing needs to query
    "which summary topics used this article" from the entry side.
    """

    __tablename__ = "summary_topics"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    summary_id = mapped_column(
        ForeignKey("summaries.id", ondelete="cascade"), nullable=False
    )
    # Display order within the summary (0-indexed).
    position = mapped_column(Integer, nullable=False)
    tag_id = mapped_column(ForeignKey("tags.id"), nullable=False)
    text = mapped_column(Text, nullable=False)

    summary = relationship("Summary", back_populates="topics")
    tag = relationship("Tag")
    entries = relationship("NewsEntryModel", secondary=summary_topic_entries)
