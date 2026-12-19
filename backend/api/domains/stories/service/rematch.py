"""Re-embedding and re-matching articles already in stories (KER-275).

Story matching used to embed an article's headline plus extracted text,
which is missing for about half of articles, so one event could end up as
several stories (KER-272). Matching now embeds the headline and RSS summary
(`grouping._embedding_text`). The one-off script
`scripts/rematch_stories.py` uses this module to bring the articles of the
last `grouping._STORY_ACTIVITY_WINDOW_DAYS` days in line:

1. `reembed_news_entries` rebuilds their embeddings, a batch per Voyage call.
2. `rematch_news_entry` compares each with every other one and joins the
   stories it matches, by the same rule as a new article
   (`grouping.join_matched_stories`), with one difference: the article is
   moved only when it is a story of its own. An article in a story with
   several articles stays in its update, and its story is merged whole, so
   the updates the splitter made are kept.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.grouping import (
    select_embedding_texts,
    select_stories_of_entries,
    select_story_entry_ids,
    set_news_entry_embeddings,
)
from api.domains.stories.service.grouping import (
    _STORY_ACTIVITY_WINDOW_DAYS,
    CandidatePool,
    _embedding_text,
    join_matched_stories,
)
from api.platform.embeddings import get_embedding_client


async def find_story_entries(db: AsyncSession) -> list[str]:
    """Every article in a story from the last `_STORY_ACTIVITY_WINDOW_DAYS`
    days, oldest first: the ones a new article can still match."""
    since = datetime.now(UTC) - timedelta(days=_STORY_ACTIVITY_WINDOW_DAYS)
    return await select_story_entry_ids(since, db)


async def reembed_news_entries(entry_ids: list[str], db: AsyncSession) -> None:
    """Rebuilds the embeddings of `entry_ids` from their headline and summary,
    in one Voyage call. Keep batches small (see `EmbeddingClient.embed_many`)."""
    texts = await select_embedding_texts(entry_ids, db)
    if not texts:
        return
    embeddings = await get_embedding_client().embed_many(
        [_embedding_text(text.title, text.summary) for text in texts]
    )
    await set_news_entry_embeddings(
        {text.id: embedding for text, embedding in zip(texts, embeddings, strict=True)},
        db,
    )


async def rematch_news_entry(
    entry_id: str, db: AsyncSession, pool: CandidatePool
) -> list[str]:
    """Joins the stories `entry_id` matches in `pool` (see the module
    docstring). Returns the articles that moved into another story's
    update, whose stories the splitter should look at again."""
    matched_entry_ids = pool.matches_of(entry_id)
    if not matched_entry_ids:
        return []
    stories = await select_stories_of_entries([entry_id, *matched_entry_ids], db)
    if len(stories) < 2:
        return []
    return await join_matched_stories(stories, [], db)
