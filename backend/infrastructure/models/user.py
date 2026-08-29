import enum
import uuid

from fastapi_users_db_sqlalchemy import GUID, SQLAlchemyBaseUserTableUUID
from fastapi_users_db_sqlalchemy.access_token import SQLAlchemyBaseAccessTokenTableUUID
from sqlalchemy import Column, Enum, ForeignKey, String, Table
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


class User(SQLAlchemyBaseUserTableUUID, Base):
    """Model representing an authenticated user.

    A user's per-tag feed preferences live in the `selected_tags` table
    (see api.crud.users), not on a relationship here: the default `normal`
    is the *absence* of a row, so an ORM collection would misrepresent it.
    """

    __tablename__ = "users"


class AccessToken(SQLAlchemyBaseAccessTokenTableUUID, Base):
    """Model representing an authentication access token."""

    __tablename__ = "access_tokens"

    # overridden because the base class hardcodes a FK to "user.id",
    # but our User table is named "users"
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), nullable=False
    )
