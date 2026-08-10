import uuid

from fastapi_users_db_sqlalchemy import GUID, SQLAlchemyBaseUserTableUUID
from fastapi_users_db_sqlalchemy.access_token import SQLAlchemyBaseAccessTokenTableUUID
from sqlalchemy import Column, ForeignKey, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from infrastructure.base import Base

selected_news_sources = Table(
    "selected_news_sources",
    Base.metadata,
    Column(
        "news_source_id",
        String(36),
        ForeignKey("news_sources.id"),
        primary_key=True,
    ),
    Column("user_id", GUID, ForeignKey("users.id"), primary_key=True),
)

selected_tags = Table(
    "selected_tags",
    Base.metadata,
    Column("tag_id", String(36), ForeignKey("tags.id"), primary_key=True),
    Column("user_id", GUID, ForeignKey("users.id"), primary_key=True),
)


class User(SQLAlchemyBaseUserTableUUID, Base):
    """Model representing an authenticated user."""

    __tablename__ = "users"

    news_sources = relationship(
        "NewsSource", secondary=selected_news_sources, backref="users"
    )
    tags = relationship("Tag", secondary=selected_tags, backref="users")


class AccessToken(SQLAlchemyBaseAccessTokenTableUUID, Base):
    """Model representing an authentication access token."""

    __tablename__ = "access_tokens"

    # overridden because the base class hardcodes a FK to "user.id",
    # but our User table is named "users"
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), nullable=False
    )
