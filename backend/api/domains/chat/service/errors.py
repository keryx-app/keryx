"""Requests story chat refuses. Each carries its HTTP status through its
`api.platform.errors` base."""

from datetime import datetime

from api.platform.errors import ConflictError, TooManyRequestsError


class ChatLimitReached(TooManyRequestsError):
    """The reader has asked today's allowance of questions."""

    def __init__(self, daily_limit: int, resets_at: datetime) -> None:
        self.daily_limit = daily_limit
        self.resets_at = resets_at
        super().__init__(
            f"You've asked today's {daily_limit} questions. "
            f"Ask again after {resets_at.isoformat()}."
        )


class ChatConversationTooLong(ConflictError):
    """The conversation holds more questions than one chat may."""

    def __init__(self, max_turns: int) -> None:
        self.max_turns = max_turns
        super().__init__(
            f"A chat holds at most {max_turns} questions. Start a new chat."
        )
