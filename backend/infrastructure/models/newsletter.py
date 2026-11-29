import enum
from uuid import uuid4

from fastapi_users_db_sqlalchemy import GUID
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import mapped_column

from infrastructure.base import Base


class NewsletterFrequency(enum.StrEnum):
    """How often a reader gets the newsletter. "Off" is not a value: it is
    the absence of a `newsletter_preferences` row, the same convention as
    `selected_tags` uses for `normal`. Adding a member here needs an
    `ALTER TYPE newsletterfrequency ADD VALUE` migration."""

    DAILY = "daily"
    WEEKLY = "weekly"


class Weekday(enum.StrEnum):
    """A day of the week, stored and exposed by name so no reader of the
    data has to know which numbering convention was used. Members are in
    calendar order, Monday first."""

    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"


class NewsletterDeliveryStatus(enum.StrEnum):
    """Where one scheduled newsletter is in its life. `pending` from the
    moment the scheduler records it; then `sent`, `skipped` (nothing to
    send, or the reader can no longer receive it) or `failed`."""

    PENDING = "pending"
    SENT = "sent"
    SKIPPED = "skipped"
    FAILED = "failed"


class NewsletterPreference(Base):
    """A reader's newsletter schedule, one row per user. `send_hour` and
    `weekday` (weekly only) are local to `timezone`.
    `next_send_at` is the next send in UTC, recomputed on every save by
    api.domains.newsletters.service.delivery.compute_next_send_at, so the hourly
    scheduler
    can find due readers with one indexed query instead of doing timezone
    math per row (see docs/superpowers/specs/2026-11-08-newsletter-design.md).
    """

    __tablename__ = "newsletter_preferences"
    __table_args__ = (
        CheckConstraint(
            "send_hour BETWEEN 0 AND 23",
            name="ck_newsletter_preferences_send_hour_range",
        ),
        CheckConstraint(
            "(frequency = 'weekly') = (weekday IS NOT NULL)",
            name="ck_newsletter_preferences_weekday_iff_weekly",
        ),
    )

    user_id = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), primary_key=True
    )
    frequency = mapped_column(
        Enum(
            NewsletterFrequency,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    send_hour = mapped_column(SmallInteger, nullable=False)
    weekday = mapped_column(
        Enum(
            Weekday,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=True,
    )
    timezone = mapped_column(String, nullable=False)
    next_send_at = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class NewsletterDelivery(Base):
    """One scheduled newsletter for one reader. The hourly scheduler
    (api.domains.newsletters.service.delivery.schedule_due_newsletters) inserts it as
    `pending` with `scheduled_for` set to the slot that came due; the
    unique `(user_id, scheduled_for)` makes a repeated run a no-op. `id`
    doubles as the Resend idempotency key when the email is sent."""

    __tablename__ = "newsletter_deliveries"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "scheduled_for",
            name="uq_newsletter_deliveries_user_id_scheduled_for",
        ),
    )

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), nullable=False
    )
    scheduled_for = mapped_column(DateTime(timezone=True), nullable=False)
    summary_id = mapped_column(
        String(36), ForeignKey("summaries.id", ondelete="set null"), nullable=True
    )
    status = mapped_column(
        Enum(
            NewsletterDeliveryStatus,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=NewsletterDeliveryStatus.PENDING,
    )
    resend_id = mapped_column(String, nullable=True)
    error = mapped_column(Text, nullable=True)
    created_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    sent_at = mapped_column(DateTime(timezone=True), nullable=True)
