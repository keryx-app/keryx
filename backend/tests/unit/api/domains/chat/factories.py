"""Story chat contexts for the chat unit tests."""

from datetime import UTC, datetime

from api.domains.stories.types import (
    StoryChatArticle,
    StoryChatContext,
    StoryChatUpdate,
)


def article(
    article_id: str,
    *,
    day: int = 18,
    has_text: bool = True,
    embedding: list[float] | None = None,
    paywalled: bool = False,
    publisher: str = "Reuters",
    title: str | None = None,
) -> StoryChatArticle:
    return StoryChatArticle(
        id=article_id,
        title=title or f"Title of {article_id}",
        url=f"https://example.com/{article_id}",
        date=datetime(2026, 12, day, tzinfo=UTC),
        publisher=publisher,
        is_paywalled=paywalled,
        has_text=has_text,
        embedding=embedding,
    )


def context(
    updates: list[tuple[str, list[StoryChatArticle]]],
    *,
    title: str | None = "Gas price cap",
    tldr: str | None = "Ministers agreed a cap.",
) -> StoryChatContext:
    """A story whose updates are `(headline, articles)`, oldest first."""
    chat_updates = [
        StoryChatUpdate(
            id=f"u{i}",
            headline=headline,
            summary=f"Summary of {headline}.",
            first_entry_at=min(a.date for a in articles),
            article_ids=[a.id for a in articles],
        )
        for i, (headline, articles) in enumerate(updates)
    ]
    return StoryChatContext(
        id="story-1",
        title=title,
        tldr=tldr,
        topics=["Energy"],
        regions=["European Union"],
        updates=chat_updates,
        articles=[a for _, articles in updates for a in articles],
    )
