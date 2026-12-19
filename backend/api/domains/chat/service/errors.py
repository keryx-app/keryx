"""Requests story chat refuses. Each carries its HTTP status through its
`api.platform.errors` base."""

from datetime import datetime

from api.platform.errors import (
    ConflictError,
    InvalidInputError,
    NotFoundError,
    ServiceUnavailableError,
    TooManyRequestsError,
)


class ChatLimitReached(TooManyRequestsError):
    """The reader has asked today's allowance of questions."""

    def __init__(self, daily_limit: int, resets_at: datetime) -> None:
        self.daily_limit = daily_limit
        self.resets_at = resets_at
        super().__init__(
            f"You've asked today's {daily_limit} questions. "
            f"Ask again after {resets_at.isoformat()}."
        )

    def details(self) -> dict[str, object]:
        return {
            "daily_limit": self.daily_limit,
            "resets_at": self.resets_at.isoformat(),
        }


class ChatConversationTooLong(ConflictError):
    """The conversation holds more questions than one chat may."""

    def __init__(self, max_turns: int) -> None:
        self.max_turns = max_turns
        super().__init__(
            f"A chat holds at most {max_turns} questions. Start a new chat."
        )


class ChatQuestionMissing(InvalidInputError):
    """The conversation doesn't end with the reader's question."""

    def __init__(self) -> None:
        super().__init__("The conversation must end with a question.")


class StoryUnavailable(NotFoundError):
    """The story doesn't exist (never did, or was merged into another)."""

    def __init__(self, story_id: str) -> None:
        self.story_id = story_id
        super().__init__("This story is no longer available.")


class ChatUnavailable(ServiceUnavailableError):
    """The model failed before writing any of the answer."""

    def __init__(self) -> None:
        super().__init__("Couldn't answer just now. Try again.")


class ChatCutOff(ServiceUnavailableError):
    """The model failed after part of the answer was streamed."""

    def __init__(self) -> None:
        super().__init__("The answer was cut off. Try again.")
