import enum
from uuid import uuid4

from fastapi_users_db_sqlalchemy import GUID
from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, func
from sqlalchemy.orm import mapped_column

from infrastructure.base import Base


class SummaryStatus(enum.StrEnum):
    """Outcome of a summary generation attempt (see
    api.services.summaries.generate_summary)."""

    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class Summary(Base):
    """A single generate/regenerate attempt of a user's "catch up" news
    digest. Every trigger inserts a new row -- summaries are kept as
    history, never overwritten (see
    docs/superpowers/specs/2026-09-20-news-summary-digest-design.md) -- so
    "the current summary" for a user is simply their most recent row by
    `created_at`.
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
