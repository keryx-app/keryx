"""LLM-based tag classification for newly-ingested news entries.

Called from the Inngest function in `api.inngest.functions` (Task 5) --
classification runs as a decoupled background job, not inline with the
`/admin/ingest` request. See
`docs/superpowers/specs/2026-08-09-llm-news-tagging-design.md`.
"""

import logging
from collections import Counter
from functools import lru_cache
from itertools import batched
from typing import Literal

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import (
    NewsEntryItem,
    select_news_entries_by_ids,
    set_news_entries_classification_status,
)
from api.crud.tags import (
    TagItem,
    select_tag_categories,
    select_tags,
    set_news_entry_tag,
)
from api.settings import get_anthropic_settings
from infrastructure.models.news import ClassificationStatus

logger = logging.getLogger(__name__)

_MODEL_NAME = "claude-haiku-4-5"

_MAX_ENTRIES_PER_CLASSIFICATION_CALL = 25
"""Caps how many entries go into a single `classify_titles` call.

`classify_titles` asks the LLM to return one `{index, tag, entities}`
object per entry as a single tool call, bounded by the model's max_tokens
(4096 by default, unset here). An unbounded batch -- e.g. the first
ingestion run across every configured news source -- can require a JSON
response too large to finish inside that budget; the tool call gets
truncated mid-JSON and fails Pydantic validation for the *entire* batch,
leaving every entry in it permanently untagged. A bounded chunk keeps the
expected response comfortably inside the default budget regardless of
total ingestion volume, and confines a single failed call to just its
chunk (see `classify_and_tag_news_entries`).

Lowered from 50 to 25 when per-article entity extraction was added: each
article's response now also carries up to `_MAX_ENTITIES_PER_ARTICLE`
short strings, roughly doubling the per-article token cost, so the batch
size is halved to keep the expected response inside the same budget."""

_SYSTEM_PROMPT = (
    "You are a news classification assistant. You will be given a list of "
    "predefined tags and a numbered list of article titles. For each article, "
    "choose the single tag that best matches its subject. If none of the tags "
    "are a confident match, return null for that article. Never return a tag "
    "that isn't in the provided list.\n\n"
    "For each article also extract the entities it is about: people, "
    "organizations, places, events, and competitions. Include an entity when "
    "it is strongly implied even if it is not named in the title -- for "
    "example, an article about a Formula 1 driver implies the entity "
    '"Formula 1", and an article about Greenland and Denmark\'s shared '
    'history implies "Denmark".\n\n'
    "Always return each entity by its full, canonical name so the same "
    "real-world thing is always written identically across articles:\n"
    '- Expand short forms and abbreviations: "Man United" -> "Manchester '
    'United", "Italian GP" -> "Italian Grand Prix".\n'
    '- Complete partial names to the full name: "Baleba" -> "Carlos Baleba", '
    '"Antonelli" -> "Kimi Antonelli".\n'
    "- Use the official name for organizations and places.\n"
    'When the article refers to something in the provided "Known entities" '
    "list, reuse that exact spelling. Return at most 5 entities per article, "
    "and an empty list when there are none.\n\n"
    "Examples:\n"
    '- "How Antonelli\'s penalty will affect Italian GP markets" (Motorsport) '
    '-> ["Kimi Antonelli", "Italian Grand Prix", "Formula 1"]\n'
    '- "Man United complete $89M signing of Baleba" (Football) -> '
    '["Manchester United", "Carlos Baleba"]\n'
    '- "Greenland to open truth commission over forced contraception of Inuit '
    'women scheme" (Europe Politics) -> ["Greenland", "Denmark", "Inuit"]'
)


class ArticleTag(BaseModel):
    index: int
    tag: str | None
    entities: list[str] = []


class ClassificationResult(BaseModel):
    articles: list[ArticleTag]


@lru_cache
def _get_agent() -> Agent:
    settings = get_anthropic_settings()
    model = AnthropicModel(
        _MODEL_NAME,
        provider=AnthropicProvider(api_key=settings.anthropic_api_key),
    )
    return Agent(model=model, system_prompt=_SYSTEM_PROMPT)


def _build_output_type(tag_titles: list[str]) -> type[BaseModel]:
    """Builds a response model whose `tag` field is a `Literal` over the
    current tag titles, so the LLM can only return one of those titles (or
    null) -- there's no separate validation step to reject a hallucinated
    tag, because the model can't structurally produce one."""

    tag_literal = Literal[tuple(tag_titles)]

    class ConstrainedArticleTag(BaseModel):
        index: int
        tag: tag_literal | None = None
        entities: list[str] = []

    class ConstrainedClassificationResult(BaseModel):
        articles: list[ConstrainedArticleTag]

    return ConstrainedClassificationResult


def _build_prompt(
    entries: list[NewsEntryItem],
    tags: list[TagItem],
    category_name_by_id: dict[str, str],
    known_entities: list[str],
) -> str:
    tag_lines = "\n".join(
        f"- {tag.title} (category: {category_name_by_id[tag.category_id]})"
        for tag in tags
    )
    article_lines = "\n".join(
        f"{index}. {entry.title}" for index, entry in enumerate(entries)
    )
    prompt = f"Tags:\n{tag_lines}\n\nArticles:\n{article_lines}"
    if known_entities:
        known_lines = "\n".join(f"- {name}" for name in known_entities)
        prompt = f"Known entities:\n{known_lines}\n\n{prompt}"
    return prompt


async def classify_titles(
    entries: list[NewsEntryItem],
    tags: list[TagItem],
    category_name_by_id: dict[str, str],
    known_entities: list[str],
) -> ClassificationResult:
    """Calls Claude once to classify every entry's title against `tags` and
    extract the entities each title is about.

    Kept separate from `classify_and_tag_news_entries` so that function's
    unit tests can mock this one function rather than the LLM call itself --
    exercising this function for real means calling the live Anthropic API,
    which unit tests must never do.
    """
    output_type = _build_output_type([tag.title for tag in tags])
    prompt = _build_prompt(entries, tags, category_name_by_id, known_entities)
    agent_result = await _get_agent().run(prompt, output_type=output_type)
    return ClassificationResult(
        articles=[article.model_dump() for article in agent_result.output.articles]
    )


async def classify_and_tag_news_entries(entry_ids: list[str], db: AsyncSession) -> None:
    """Classifies each of `entry_ids` against the current `Tag` list,
    persists the chosen tag, and records the outcome via
    `classification_status`/`classification_model` on every entry. Entries
    the LLM has no confident match for are left untagged but marked
    `UNCATEGORIZED` -- distinct from `FAILED`, which covers everything that
    went wrong rather than settled on "no match" (a chunk-level exception,
    a response that never covers a given entry, or a malformed individual
    response)."""

    tags = await select_tags(db)
    if not tags:
        logger.info(
            "No tags configured; skipping classification for %d entries",
            len(entry_ids),
        )
        return

    entries = await select_news_entries_by_ids(entry_ids, db)
    if not entries:
        return

    categories = await select_tag_categories(db)
    category_name_by_id = {category.id: category.name for category in categories}
    tags_by_title = {tag.title: tag for tag in tags}

    tagged_by_category: Counter[str] = Counter()

    for chunk in batched(entries, _MAX_ENTRIES_PER_CLASSIFICATION_CALL):
        chunk = list(chunk)
        chunk_ids = [entry.id for entry in chunk]
        try:
            result = await classify_titles(chunk, tags, category_name_by_id, [])
        except Exception:
            # Best-effort, same as an unconfident match below: leave this
            # chunk's entries untagged rather than letting one bad chunk
            # (oversized response, transient LLM error) take down the rest
            # of an otherwise-healthy batch.
            logger.exception(
                "Classification failed for a batch of %d entries; leaving "
                "them untagged",
                len(chunk),
            )
            await set_news_entries_classification_status(
                chunk_ids, ClassificationStatus.FAILED, _MODEL_NAME, db
            )
            continue

        # Default every entry in this chunk to FAILED before processing
        # individual results below -- covers an LLM response that never
        # mentions a given entry's index at all, or references an
        # out-of-range one, neither of which can otherwise be tied back to
        # a specific entry. Entries the loop below successfully processes
        # overwrite this with their real outcome.
        await set_news_entries_classification_status(
            chunk_ids, ClassificationStatus.FAILED, _MODEL_NAME, db
        )

        for article in result.articles:
            if not 0 <= article.index < len(chunk):
                logger.warning(
                    "LLM returned out-of-range article index %d; skipping",
                    article.index,
                )
                continue
            entry = chunk[article.index]

            if article.tag is None:
                await set_news_entries_classification_status(
                    [entry.id], ClassificationStatus.UNCATEGORIZED, _MODEL_NAME, db
                )
                continue

            tag = tags_by_title.get(article.tag)
            if tag is None:
                logger.warning("LLM returned unknown tag %r; skipping", article.tag)
                continue

            await set_news_entry_tag(entry.id, tag.id, db)
            await set_news_entries_classification_status(
                [entry.id], ClassificationStatus.CLASSIFIED, _MODEL_NAME, db
            )
            tagged_by_category[category_name_by_id[tag.category_id]] += 1

    untagged_count = len(entries) - sum(tagged_by_category.values())
    breakdown = ", ".join(
        f"{category}: {count}" for category, count in tagged_by_category.items()
    )
    logger.info(
        "Classified %d entries (%s%suntagged: %d)",
        len(entries),
        breakdown,
        ", " if breakdown else "",
        untagged_count,
    )
