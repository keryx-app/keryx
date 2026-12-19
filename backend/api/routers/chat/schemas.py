"""HTTP contract of story chat (KER-305)."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

# Generous bounds: the service enforces the real turn limit with a clear
# error; these only stop oversized payloads.
MAX_MESSAGES = 40
MAX_QUESTION_CHARS = 1_000
MAX_MESSAGE_CHARS = 8_000


class StoryChatEventType(StrEnum):
    """The names of the server-sent events an answer streams."""

    DELTA = "delta"
    DONE = "done"
    ERROR = "error"


class StoryChatMessageIn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


class StoryChatIn(BaseModel):
    """The conversation so far, oldest first, ending with the new question."""

    messages: list[StoryChatMessageIn] = Field(min_length=1, max_length=MAX_MESSAGES)


class StoryChatCitationOut(BaseModel):
    ref: str
    article_id: str
    publisher: str
    title: str
    url: str


class StoryChatDeltaOut(BaseModel):
    """`event: delta`: more of the answer."""

    text: str


class StoryChatDoneOut(BaseModel):
    """`event: done`: the answer is complete."""

    citations: list[StoryChatCitationOut]
    remaining_today: int


class StoryChatErrorOut(BaseModel):
    """`event: error`: the answer broke off; nothing was logged or counted."""

    code: Literal["cut_off"]
    message: str


class StoryChatEventsOut(BaseModel):
    """Documents the `text/event-stream` events by name; never sent as JSON."""

    delta: StoryChatDeltaOut
    done: StoryChatDoneOut
    error: StoryChatErrorOut
