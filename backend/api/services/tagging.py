"""LLM-based tag classification for newly-ingested news entries.

Called from the Inngest function in `api.inngest.functions` (Task 5) --
classification runs as a decoupled background job, not inline with the
`/admin/ingest` request. See
`docs/superpowers/specs/2026-08-09-llm-news-tagging-design.md`.
"""

import logging
from collections import Counter
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import NewsEntryItem, select_news_entries_by_ids
from api.crud.tags import (
    TagItem,
    select_tag_categories,
    select_tags,
    set_news_entry_tag,
)
from api.settings import get_anthropic_settings

logger = logging.getLogger(__name__)

_MODEL_NAME = "claude-haiku-4-5"

_SYSTEM_PROMPT = (
    "You are a news classification assistant. You will be given a list of "
    "predefined tags and a numbered list of article titles. For each article, "
    "choose the single tag that best matches its subject. If none of the tags "
    "are a confident match, return null for that article. Never return a tag "
    "that isn't in the provided list."
)


class ArticleTag(BaseModel):
    index: int
    tag: str | None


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

    class ConstrainedClassificationResult(BaseModel):
        articles: list[ConstrainedArticleTag]

    return ConstrainedClassificationResult


def _build_prompt(
    entries: list[NewsEntryItem],
    tags: list[TagItem],
    category_name_by_id: dict[str, str],
) -> str:
    tag_lines = "\n".join(
        f"- {tag.title} (category: {category_name_by_id[tag.category_id]})"
        for tag in tags
    )
    article_lines = "\n".join(
        f"{index}. {entry.title}" for index, entry in enumerate(entries)
    )
    return f"Tags:\n{tag_lines}\n\nArticles:\n{article_lines}"


async def classify_titles(
    entries: list[NewsEntryItem],
    tags: list[TagItem],
    category_name_by_id: dict[str, str],
) -> ClassificationResult:
    """Calls Claude once to classify every entry's title against `tags`.

    Kept separate from `classify_and_tag_news_entries` so that function's
    unit tests can mock this one function rather than the LLM call itself --
    exercising this function for real means calling the live Anthropic API,
    which unit tests must never do.
    """
    output_type = _build_output_type([tag.title for tag in tags])
    prompt = _build_prompt(entries, tags, category_name_by_id)
    agent_result = await _get_agent().run(prompt, output_type=output_type)
    return ClassificationResult(
        articles=[article.model_dump() for article in agent_result.output.articles]
    )


async def classify_and_tag_news_entries(entry_ids: list[str], db: AsyncSession) -> None:
    """Classifies each of `entry_ids` against the current `Tag` list and
    persists the chosen tag. Entries the LLM has no confident match for are
    left untagged rather than falling back to any default."""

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

    result = await classify_titles(entries, tags, category_name_by_id)

    tagged_by_category: Counter[str] = Counter()

    for article in result.articles:
        if article.tag is None:
            continue
        if not 0 <= article.index < len(entries):
            logger.warning(
                "LLM returned out-of-range article index %d; skipping", article.index
            )
            continue
        tag = tags_by_title.get(article.tag)
        if tag is None:
            logger.warning("LLM returned unknown tag %r; skipping", article.tag)
            continue
        entry = entries[article.index]
        await set_news_entry_tag(entry.id, tag.id, db)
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
