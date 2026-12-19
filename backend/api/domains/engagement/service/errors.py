"""Errors the engagement services raise for ids that don't exist."""

from api.platform.errors import NotFoundError


class NewsEntryNotFoundError(NotFoundError):
    def __init__(self, news_entry_id: str):
        self.news_entry_id = news_entry_id
        super().__init__(f"News entry not found: {news_entry_id}")


class StoryUpdateNotFoundError(NotFoundError):
    """An expand event named an id that isn't a story update."""

    def __init__(self, item_id: str):
        self.item_id = item_id
        super().__init__(f"Story not found: {item_id}")
