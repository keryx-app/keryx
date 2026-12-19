from uuid import uuid4

from fastapi_users_db_sqlalchemy import GUID
from sqlalchemy import (
    ARRAY,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import mapped_column

from infrastructure.base import Base


class ChatMessage(Base):
    """One question a reader asked in story chat and the answer they got
    (KER-303), kept 90 days to check answer quality. Only completed answers
    are logged, so the rows since UTC midnight are the reader's questions
    today, which `api.domains.chat.service.usage` caps.

    `story_id` is set to NULL when the story goes away (a merge deletes the
    story merged away), so the row stays for review. `cited_article_ids` are
    the articles the answer cited; `dropped_citations` counts the markers
    that pointed at no article in the story.
    """

    __tablename__ = "chat_messages"
    __table_args__ = (
        Index("ix_chat_messages_user_id_created_at", "user_id", "created_at"),
    )

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), nullable=False
    )
    story_id = mapped_column(
        String(36), ForeignKey("stories.id", ondelete="set null"), nullable=True
    )
    question = mapped_column(Text, nullable=False)
    answer = mapped_column(Text, nullable=False)
    cited_article_ids = mapped_column(
        ARRAY(String(36)), nullable=False, server_default=text("'{}'")
    )
    dropped_citations = mapped_column(Integer, nullable=False, server_default=text("0"))
    model = mapped_column(String, nullable=False)
    input_tokens = mapped_column(Integer, nullable=False)
    output_tokens = mapped_column(Integer, nullable=False)
    cache_read_tokens = mapped_column(Integer, nullable=False)
    created_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
