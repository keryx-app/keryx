"""Plain types of the chat domain."""

import uuid

from pydantic import BaseModel


class ChatMessageRecord(BaseModel):
    """One completed question and answer, as it is logged."""

    user_id: uuid.UUID
    story_id: str
    question: str
    answer: str
    cited_article_ids: list[str]
    dropped_citations: int
    model: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
