import enum
from uuid import uuid4

from fastapi_users_db_sqlalchemy import GUID
from sqlalchemy import DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import mapped_column

from infrastructure.base import Base


class Plan(enum.StrEnum):
    """The plan a user is subscribed to. What each plan allows lives in
    `api.domains.users.service.subscriptions.PLAN_LIMITS`, not in the database, so a
    limit change is a deploy rather than a data migration. Adding a member
    here needs an `ALTER TYPE plan ADD VALUE` migration."""

    FREE = "free"


class Subscription(Base):
    """Which plan a user is on. Exactly one row per user: created on signup
    (api/auth.py), by the seed script (scripts/seed_user.py), and backfilled
    for pre-existing users by the migration that added this table."""

    __tablename__ = "subscriptions"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), nullable=False, unique=True
    )
    plan = mapped_column(
        Enum(
            Plan,
            name="plan",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=Plan.FREE,
        server_default=Plan.FREE.value,
    )
    created_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
