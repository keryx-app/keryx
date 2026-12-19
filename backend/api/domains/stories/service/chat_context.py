"""What story chat knows about one story (KER-302).

- `get_story_chat_context`: the story's title, TLDR, topics, subject
  regions, its updates oldest first, and its articles with whether their
  extracted text exists and their embedding. The same story the story page
  shows: every update and article, whatever the reader has muted. The title
  falls back the way the story page's does. `None` for a story that doesn't
  exist (never did, or was merged into another).
- `get_story_article_text`: one article's extracted text, only when the
  article belongs to the story, so a chat about one story can never read
  another story's articles.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.articles import (
    select_chat_article_facts,
    select_story_article_text,
    select_subject_regions,
)
from api.domains.stories.crud.views import select_story_page
from api.domains.stories.service.pages import region_chips
from api.domains.stories.types import (
    ChatArticleFacts,
    StoryChatArticle,
    StoryChatContext,
    StoryChatUpdate,
)

_NO_FACTS = ChatArticleFacts(has_text=False, embedding=None)


async def get_story_chat_context(
    story_id: str, db: AsyncSession
) -> StoryChatContext | None:
    """See the module docstring."""
    page = await select_story_page(story_id, db)
    if page is None:
        return None
    entry_ids = [a.id for update in page.updates for a in update.articles]
    facts = await select_chat_article_facts(entry_ids, db)
    regions = await select_subject_regions(entry_ids, db)

    updates = [
        StoryChatUpdate(
            id=update.id,
            headline=update.headline or update.articles[0].title,
            summary=update.summary,
            first_entry_at=update.first_entry_at,
            article_ids=[a.id for a in update.articles],
        )
        for update in page.updates
    ]
    articles = [
        StoryChatArticle(
            **article.model_dump(),
            **facts.get(article.id, _NO_FACTS).model_dump(),
        )
        for update in page.updates
        for article in update.articles
    ]
    return StoryChatContext(
        id=page.id,
        title=page.title or (updates[0].headline if updates else None),
        tldr=page.tldr,
        topics=list(dict.fromkeys(update.tag_title for update in page.updates)),
        regions=[chip.name for chip in region_chips(entry_ids, regions, limit=None)],
        updates=updates,
        articles=articles,
    )


async def get_story_article_text(
    story_id: str, article_id: str, db: AsyncSession
) -> str | None:
    """See the module docstring."""
    return await select_story_article_text(story_id, article_id, db)
