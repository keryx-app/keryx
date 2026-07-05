import enum
from uuid import uuid4

from sqlalchemy import DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import mapped_column, relationship

from infrastructure.base import Base


class FeedType(enum.StrEnum):
    """Enum representing the type of feed."""

    RSS = "rss"


class NewsSource(Base):
    """Model representing a news source."""

    __tablename__ = "news_sources"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name = mapped_column(String, nullable=False)
    feed_url = mapped_column(String, nullable=False)
    feed_type = mapped_column(Enum(FeedType), nullable=False, default=FeedType.RSS)
    # relationship to the news entries that belong to this source
    news_entries = relationship("NewsEntryModel", back_populates="news_source")


class NewsEntryModel(Base):
    """Model representing a news entry."""

    __tablename__ = "news_entries"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title = mapped_column(String, nullable=False)
    url = mapped_column(String, nullable=False)
    date = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # the id that the news source has in the external system (e.g. RSS feed, API, etc.)
    external_id = mapped_column(String, nullable=True, unique=True)
    # relationship to the news source that this entry belongs to
    news_source_id = mapped_column(ForeignKey("news_sources.id"), nullable=False)
    news_source = relationship("NewsSource", back_populates="news_entries")
