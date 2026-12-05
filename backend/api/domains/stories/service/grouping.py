"""Similarity-based story matching for newly-classified entries (KER-221).

Called once per entry from the Inngest function in `api.inngest.functions`
(`process_ingested_entries`) -- each entry is retried on its own inside its
step, so a slow embedding call or an unlucky match never affects the rest
of the batch. The step loads one `CandidatePool` and shares it across its
entries, so the candidates' embeddings are read once per step, not once per
entry.

Rules, for a CLASSIFIED entry with a tag:

1. It becomes a story of its own (one update, keyed by its id) before the
   embedding call, so it's never left without an update.
2. Its embedding, built from its headline and RSS summary (see
   `_embedding_text`), is compared with every embedded article ingested in the
   last `_STORY_ACTIVITY_WINDOW_DAYS` days, whatever their tag. Cosine
   similarity >= `_SIMILARITY_THRESHOLD` is a match.
3. No match -> it stays a story of its own.
4. Otherwise the target is the oldest matched story with more than one
   article, or, when every matched story is a lone article, the oldest of
   those. Other matched stories with several articles are merged into it,
   keeping their updates. The entry and the other lone matched articles
   join the target's latest update.
5. When that update has just gained its second article and has no headline
   yet, one is written from its articles' titles. Joins don't rewrite it.
"""

import logging
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import numpy as np
from pydantic import BaseModel
from pydantic_ai import Agent
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.assignment import select_story_update_article_titles
from api.domains.stories.crud.grouping import (
    select_grouping_pool,
    select_latest_story_update,
    select_news_entry_grouping_info,
    select_stories_of_entries,
    select_unembedded_entry_ids,
    set_news_entry_embedding,
)
from api.domains.stories.crud.updates import (
    add_entries_to_story_update,
    merge_stories,
    update_story_update_headline,
    upsert_standalone_story_update,
)
from api.domains.stories.types import MatchedStoryItem
from api.platform.embeddings import generate_embedding
from api.platform.llm import HAIKU_MODEL, build_agent
from infrastructure.models.news import ClassificationStatus

logger = logging.getLogger(__name__)

_STORY_ACTIVITY_WINDOW_DAYS = 14
"""How far back (by ingested_at) an article can be and still be matched by
a newly-classified entry. A story stays open while it keeps getting
articles; after this many quiet days a revival starts a new story."""

_SIMILARITY_THRESHOLD = 0.85
"""Cosine similarity floor for two entries to be considered the same story.
Starting value -- tune by observation, same as this codebase's other
empirically-set constants (e.g. tagging.py's _MAX_ENTRIES_PER_CLASSIFICATION_CALL)."""

_TITLE_MODEL_NAME = HAIKU_MODEL

_TITLE_SYSTEM_PROMPT = (
    "You are a news editor. You will be given the headlines of several "
    "articles from different sources that all cover the same underlying "
    "story. Write a single short, neutral title (under 12 words) that "
    "summarizes the story without favoring any one source's phrasing. Do "
    "not use quotation marks."
)


class GroupTitle(BaseModel):
    title: str


@lru_cache
def _get_title_agent() -> Agent:
    return build_agent(_TITLE_MODEL_NAME, _TITLE_SYSTEM_PROMPT, effort="low")


async def generate_group_title(member_titles: list[str]) -> str:
    """Calls Claude once to synthesize a short neutral title summarizing
    every current member's headline. Kept separate from `group_news_entry`
    so that function's unit tests can mock this one rather than the LLM
    call itself."""
    prompt = "Headlines:\n" + "\n".join(f"- {title}" for title in member_titles)
    agent_result = await _get_title_agent().run(prompt, output_type=GroupTitle)
    return agent_result.output.title


class CandidatePool:
    """Unit-normalised embeddings of the articles a grouping step compares
    against, as one float32 matrix. Entries embedded during the step are
    added, so two same-story entries in one step still find each other."""

    def __init__(self, entries: list[tuple[str, list[float]]]):
        self._ids: list[str] = []
        self._rows: list[np.ndarray] = []
        self._matrix: np.ndarray | None = None
        for entry_id, embedding in entries:
            self.add(entry_id, embedding)

    def add(self, entry_id: str, embedding: list[float]) -> None:
        vector = _normalised(embedding)
        if vector is None:
            return
        if entry_id in self._ids:
            self._rows[self._ids.index(entry_id)] = vector
        else:
            self._ids.append(entry_id)
            self._rows.append(vector)
        self._matrix = None

    def matches(self, embedding: list[float], exclude_entry_id: str) -> list[str]:
        """Ids of the articles at or above `_SIMILARITY_THRESHOLD`."""
        vector = _normalised(embedding)
        if vector is None or not self._rows:
            return []
        if self._matrix is None:
            self._matrix = np.vstack(self._rows)
        similarities = self._matrix @ vector
        return [
            self._ids[i]
            for i in np.flatnonzero(similarities >= _SIMILARITY_THRESHOLD)
            if self._ids[i] != exclude_entry_id
        ]

    def matches_of(self, entry_id: str) -> list[str]:
        """Ids of the other articles matching `entry_id`, an article already
        in the pool. Empty when it isn't in the pool."""
        if entry_id not in self._ids:
            return []
        vector = self._rows[self._ids.index(entry_id)]
        return self.matches(vector.tolist(), entry_id)


def _normalised(embedding: list[float]) -> np.ndarray | None:
    vector = np.asarray(embedding, dtype=np.float32)
    norm = float(np.linalg.norm(vector))
    if norm == 0.0:
        return None
    return vector / norm


async def load_candidate_pool(db: AsyncSession) -> CandidatePool:
    """The pool one grouping step shares: every embedded article from the
    last `_STORY_ACTIVITY_WINDOW_DAYS` days."""
    since = datetime.now(UTC) - timedelta(days=_STORY_ACTIVITY_WINDOW_DAYS)
    entries = await select_grouping_pool(since, db)
    return CandidatePool([(entry.id, entry.embedding) for entry in entries])


async def find_unembedded_entries(db: AsyncSession) -> list[str]:
    """Articles from the last `_STORY_ACTIVITY_WINDOW_DAYS` days whose
    embedding call failed, oldest first. Passing each to `group_news_entry`
    again matches them to a story. Older ones can no longer match, so they
    are left alone."""
    since = datetime.now(UTC) - timedelta(days=_STORY_ACTIVITY_WINDOW_DAYS)
    return await select_unembedded_entry_ids(since, db)


def _embedding_text(title: str, summary: str | None) -> str:
    """The headline and the feed's RSS summary. Not the extracted article
    text: extraction fails for about half of articles (paywalls, blocked
    sites), and a headline-only embedding scores far below a headline + text
    one even for the same event, which split one event into several stories
    (KER-272). Nearly every feed item has a summary, so every article gets
    the same kind of input."""
    if summary:
        return f"{title}\n{summary}"
    return title


async def group_news_entry(
    entry_id: str, db: AsyncSession, pool: CandidatePool | None = None
) -> None:
    """Embeds `entry_id` and matches it to a story. See the module docstring
    for the rules. `pool` is the step's shared `CandidatePool`; without one,
    a fresh pool is loaded for this entry alone."""
    info = await select_news_entry_grouping_info(entry_id, db)
    if info is None:
        return
    if info.classification_status != ClassificationStatus.CLASSIFIED:
        return
    if info.tag_id is None:
        return

    await upsert_standalone_story_update(entry_id, info.tag_id, db)

    embedding = await generate_embedding(_embedding_text(info.title, info.summary))
    await set_news_entry_embedding(entry_id, embedding, db)

    if pool is None:
        pool = await load_candidate_pool(db)
    matched_entry_ids = pool.matches(embedding, entry_id)
    pool.add(entry_id, embedding)
    if not matched_entry_ids:
        return

    stories = await select_stories_of_entries(matched_entry_ids, db)
    if not stories:
        return
    await join_matched_stories(stories, [entry_id], db)


async def join_matched_stories(
    stories: list[MatchedStoryItem], joining_entry_ids: list[str], db: AsyncSession
) -> list[str]:
    """Rule 4 of the module docstring: picks the target among `stories`,
    merges the other stories with several articles into it (keeping their
    updates), and moves `joining_entry_ids` and the articles of the other
    lone stories into its latest update, then applies rule 5. Returns the
    lone stories' articles that moved."""
    multi = [story for story in stories if story.article_count > 1]
    target = min(multi or stories, key=lambda story: (story.created_at, story.id))

    absorbed_ids = [story.id for story in multi if story.id != target.id]
    await merge_stories(target.id, absorbed_ids, db)

    lone_entry_ids = [
        entry
        for story in stories
        if story.article_count == 1 and story.id != target.id
        for entry in story.matched_entry_ids
    ]
    moving = [*joining_entry_ids, *lone_entry_ids]
    if not moving:
        return []
    latest = await select_latest_story_update(target.id, db)
    await add_entries_to_story_update(latest.id, moving, db)

    if latest.headline is None:
        titles = await select_story_update_article_titles(latest.id, db)
        if len(titles) > 1:
            headline = await generate_group_title(titles)
            await update_story_update_headline(latest.id, headline, db)
    return lone_entry_ids
