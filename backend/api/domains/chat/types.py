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


class ChatCitation(BaseModel):
    """An article an answer cites."""

    ref: str
    article_id: str
    publisher: str
    title: str
    url: str


class ChatDelta(BaseModel):
    """More text of the answer being streamed."""

    text: str


class ChatDone(BaseModel):
    """The answer ended: what it cited, and the questions left today."""

    citations: list[ChatCitation]
    remaining_today: int
