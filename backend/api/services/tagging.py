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

from api.crud.entities import (
    link_entities_to_news_entry,
    select_entity_names_by_link_count,
)
from api.crud.news import (
    NewsEntryItem,
    select_news_entries_by_ids,
    set_news_entries_classification_status,
)
from api.crud.regions import link_regions_to_news_entry
from api.crud.tags import set_news_entry_tag
from api.domains.taxonomy.crud.entities import get_or_create_entities
from api.domains.taxonomy.crud.regions import select_regions
from api.domains.taxonomy.crud.tags import select_tag_categories, select_tags
from api.domains.taxonomy.types import RegionItem, TagItem
from api.platform.settings import get_anthropic_settings
from infrastructure.models.news import ClassificationStatus, RegionKind, RegionRole

logger = logging.getLogger(__name__)

_MODEL_NAME = "claude-haiku-4-5"

_ENTITY_VOCAB_LIMIT = 500
"""How many known-entity names to feed the LLM as a canonical vocabulary
(most-linked first). Bounds prompt growth as the `entities` table grows
while still anchoring the model to the entities that carry real signal."""

_MAX_ENTITIES_PER_ARTICLE = 5
"""Upper bound on entities persisted per article. The LLM is asked for at
most this many; `_clean_entity_names` enforces it defensively."""

_MAX_REGIONS_PER_ARTICLE = 5
"""Upper bound on regions persisted per article. The LLM is asked for at
most this many; `_clean_region_tags` enforces it defensively."""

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

_CONTENT_TRUNCATION_CHARS = 1500
"""Cap on how much of each article's extracted `content`
(api.services.content_extraction) is included in the classification
prompt. Keeps a batch of `_MAX_ENTRIES_PER_CLASSIFICATION_CALL` articles'
total prompt size close to what it was title-only -- full article text
would otherwise dominate it."""

_SYSTEM_PROMPT = (
    "You are a news classification assistant. You will be given a list of "
    "predefined tags and a numbered list of articles, each with a title and, "
    "when available, an excerpt of the article's body text beneath it. Use "
    "the excerpt as additional context when present, but every article has "
    "at least a title. For each article, "
    "choose the single tag that best matches its subject. If none of the tags "
    "are a confident match, return null for that article. Never return a tag "
    "that isn't in the provided list.\n\n"
    "Some articles are not news stories and must be rejected: quizzes, "
    "polls that ask readers to vote, and live coverage (live blogs, live "
    "scores, minute-by-minute or as-it-happens updates). For those, set "
    '"rejected" to true and return a null tag, no entities and no regions. '
    "Judge the format, not the topic: a report on a finished match, an "
    "article about opinion poll results, or a regular story about an event "
    'is still news. Set "rejected" to false for every article that is not '
    "a quiz, a reader poll or live coverage.\n\n"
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
    "For each article also identify up to 5 regions it concerns, chosen only "
    "from the provided region catalog of countries and alliances. Each "
    "region is judged on its own; none implies another:\n"
    "- Tag every country the story is about, not just one.\n"
    "- Tag an alliance (such as the EU or NATO) only when the alliance itself "
    "acts or is the subject -- its institutions, summits, decisions or "
    "operations. Never tag an alliance just because one of its member "
    'countries appears: a story about a French election gets "France", not '
    '"EU" or "NATO".\n'
    "- A story about a whole part of the world (e.g. a heatwave across "
    "southern Europe) gets the countries it names, or no regions if it names "
    "none.\n"
    'For each region, also classify its role: "subject" when the article is '
    'centrally about that region, "involved" when the region is an active '
    'participant but not the focus, and "mentioned" when it is only '
    "incidental context. Return an empty list when no region applies, "
    "including stories with no regional angle at all.\n\n"
    "Examples:\n"
    '- "How Antonelli\'s penalty will affect Italian GP markets" (Motorsport) '
    '-> entities ["Kimi Antonelli", "Italian Grand Prix", "Formula 1"]\n'
    '- "Man United complete $89M signing of Baleba" (Football) -> entities '
    '["Manchester United", "Carlos Baleba"]\n'
    '- "Greenland to open truth commission over forced contraception of Inuit '
    'women scheme" (Politics) -> entities ["Greenland", "Denmark", '
    '"Inuit"], regions "Greenland" (subject), "Denmark" (involved)\n'
    '- "France raises retirement age amid union protests" (Politics) -> '
    'region "France" (subject), not "EU"\n'
    '- "EU fines Apple over Irish tax deal" (Business) -> regions "EU" '
    '(subject), "Ireland" (involved)\n'
    '- "Germany and France sign defence pact" (Politics) -> regions '
    '"Germany" (subject), "France" (subject), not "EU" or "NATO"\n'
    '- "NATO leaders meet in Vilnius" (Politics) -> regions "NATO" '
    '(subject), "Lithuania" (mentioned)\n'
    '- "Scientists discover new exoplanet 400 light-years away" (Science) -> '
    "no regions\n"
    '- "Quiz: How well do you know this week\'s news?" -> rejected\n'
    '- "Live: Arsenal v Chelsea - Premier League updates" -> rejected\n'
    '- "Poll: Who should be the next England manager? Vote now" -> rejected\n'
    '- "Arsenal beat Chelsea 2-1 to go top of the league" (Football) -> '
    "not rejected\n"
    '- "New poll shows support for the government falling" (Politics) -> '
    "not rejected"
)


class RegionTag(BaseModel):
    name: str
    role: RegionRole


class ArticleTag(BaseModel):
    index: int
    tag: str | None
    entities: list[str] = []
    regions: list[RegionTag] = []
    rejected: bool = False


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


def _build_output_type(
    tag_titles: list[str], region_names: list[str]
) -> type[BaseModel]:
    """Builds a response model whose `tag` field is a `Literal` over the
    current tag titles (so the LLM can only return one of those titles, or
    null) and whose `regions[].name` field is a `Literal` over the current
    region catalog names -- same technique, for the same reason: there's no
    separate validation step to reject a hallucinated tag or region, because
    the model can't structurally produce one.

    When `region_names` is empty (e.g. the region catalog hasn't been seeded
    in this environment), the region-name Literal falls back to a single
    sentinel value that never appears in the prompt's catalog listing, so
    the LLM has nothing valid to return and every article's `regions` stays
    empty -- the rest of classification is unaffected.
    """

    tag_literal = Literal[tuple(tag_titles)]
    region_literal = (
        Literal[tuple(region_names)]
        if region_names
        else Literal["__no_regions_seeded__"]
    )

    class ConstrainedRegionTag(BaseModel):
        name: region_literal
        role: RegionRole

    class ConstrainedArticleTag(BaseModel):
        index: int
        tag: tag_literal | None = None
        entities: list[str] = []
        regions: list[ConstrainedRegionTag] = []
        rejected: bool = False

    class ConstrainedClassificationResult(BaseModel):
        articles: list[ConstrainedArticleTag]

    return ConstrainedClassificationResult


def _format_article_line(index: int, entry: NewsEntryItem) -> str:
    line = f"{index}. {entry.title}"
    if entry.content:
        line = f"{line}\n{entry.content[:_CONTENT_TRUNCATION_CHARS]}"
    return line


def _build_region_catalog_lines(regions: list[RegionItem]) -> str:
    """One line per region with its kind, e.g. "- France (country)" or
    "- EU (alliance)" -- the kind is what tells the LLM which rule applies.
    No hierarchy context: tags are independent of each other (KER-149)."""
    return "\n".join(f"- {region.name} ({region.kind})" for region in regions)


def _build_prompt(
    entries: list[NewsEntryItem],
    tags: list[TagItem],
    category_name_by_id: dict[str, str],
    known_entities: list[str],
    regions: list[RegionItem],
) -> str:
    tag_lines = "\n".join(
        f"- {tag.title} (category: {category_name_by_id[tag.category_id]})"
        for tag in tags
    )
    article_lines = "\n".join(
        _format_article_line(index, entry) for index, entry in enumerate(entries)
    )
    blocks = [f"Tags:\n{tag_lines}"]
    if regions:
        blocks.append(f"Regions:\n{_build_region_catalog_lines(regions)}")
    if known_entities:
        known_lines = "\n".join(f"- {name}" for name in known_entities)
        blocks.insert(0, f"Known entities:\n{known_lines}")
    blocks.append(f"Articles:\n{article_lines}")
    return "\n\n".join(blocks)


def _clean_entity_names(raw: list[str]) -> list[str]:
    """Normalises the LLM's raw entity strings for persistence: trims
    whitespace, drops blanks, de-duplicates case-insensitively (keeping the
    first spelling seen), and truncates to `_MAX_ENTITIES_PER_ARTICLE`."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for name in raw:
        stripped = name.strip()
        key = stripped.casefold()
        if not stripped or key in seen:
            continue
        seen.add(key)
        cleaned.append(stripped)
        if len(cleaned) == _MAX_ENTITIES_PER_ARTICLE:
            break
    return cleaned


def _clean_region_tags(raw: list[RegionTag]) -> list[RegionTag]:
    """Normalises the LLM's raw region tags for persistence: drops repeat
    region names (keeping the first-seen role for that name), and truncates
    to `_MAX_REGIONS_PER_ARTICLE`."""
    cleaned: list[RegionTag] = []
    seen: set[str] = set()
    for region_tag in raw:
        if region_tag.name in seen:
            continue
        seen.add(region_tag.name)
        cleaned.append(region_tag)
        if len(cleaned) == _MAX_REGIONS_PER_ARTICLE:
            break
    return cleaned


async def classify_titles(
    entries: list[NewsEntryItem],
    tags: list[TagItem],
    category_name_by_id: dict[str, str],
    known_entities: list[str],
    regions: list[RegionItem],
) -> ClassificationResult:
    """Calls Claude once to classify every entry's title against `tags`,
    extract the entities each title is about, tag up to 5 regions (each
    with a role) chosen from `regions`, and flag quizzes, reader polls and
    live coverage as rejected (KER-100).

    Kept separate from `classify_and_tag_news_entries` so that function's
    unit tests can mock this one function rather than the LLM call itself --
    exercising this function for real means calling the live Anthropic API,
    which unit tests must never do.
    """
    output_type = _build_output_type(
        [tag.title for tag in tags], [region.name for region in regions]
    )
    prompt = _build_prompt(entries, tags, category_name_by_id, known_entities, regions)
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
    response). Entries the LLM rejects as quizzes, reader polls or live
    coverage (KER-100) are also marked `UNCATEGORIZED`, with no tag,
    entities or regions, so they are never served to users."""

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

    try:
        known_entities = await select_entity_names_by_link_count(
            _ENTITY_VOCAB_LIMIT, db
        )
    except Exception:
        logger.warning(
            "Could not load the known-entity vocabulary; classifying without it",
            exc_info=False,
        )
        known_entities = []

    try:
        # Areas only group countries for display (KER-149), so they are
        # left out of the catalog -- the LLM can't tag them.
        regions_catalog = [
            region
            for region in await select_regions(db)
            if region.kind != RegionKind.AREA
        ]
    except Exception:
        logger.warning(
            "Could not load the region catalog; classifying without regions",
            exc_info=False,
        )
        regions_catalog = []
    region_by_name = {region.name: region for region in regions_catalog}

    tagged_by_category: Counter[str] = Counter()
    entities_linked = 0
    regions_linked = 0
    rejected_count = 0

    for chunk in batched(entries, _MAX_ENTRIES_PER_CLASSIFICATION_CALL):
        chunk = list(chunk)
        chunk_ids = [entry.id for entry in chunk]
        try:
            result = await classify_titles(
                chunk, tags, category_name_by_id, known_entities, regions_catalog
            )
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

            if article.rejected:
                # Quizzes, reader polls and live coverage aren't news
                # (KER-100). Left untagged -- the user feed only serves
                # tagged entries -- whatever tag the LLM also returned, and
                # skipped before entity/region enrichment so they never feed
                # the known-entity vocabulary.
                await set_news_entries_classification_status(
                    [entry.id], ClassificationStatus.UNCATEGORIZED, _MODEL_NAME, db
                )
                rejected_count += 1
                continue

            # Entity extraction is best-effort enrichment: persist whatever
            # the LLM returned for this entry regardless of its tag outcome,
            # and never let a DB error here change the entry's tag or
            # classification_status.
            try:
                names = _clean_entity_names(article.entities)
                if names:
                    id_map = await get_or_create_entities(names, db)
                    await link_entities_to_news_entry(
                        entry.id, list(id_map.values()), db
                    )
                    entities_linked += len(id_map)
            except Exception:
                logger.exception(
                    "Entity persistence failed for an entry; leaving it "
                    "without entities"
                )

            # Region tagging is likewise best-effort enrichment, isolated
            # the same way: a region-persistence failure, or an LLM region
            # name that doesn't resolve against the catalog, never affects
            # this entry's tag or classification_status.
            try:
                region_tags = _clean_region_tags(article.regions)
                region_roles: dict[str, RegionRole] = {}
                for region_tag in region_tags:
                    region = region_by_name.get(region_tag.name)
                    if region is None:
                        logger.warning(
                            "LLM returned unknown region %r; skipping",
                            region_tag.name,
                        )
                        continue
                    region_roles[region.id] = region_tag.role
                if region_roles:
                    await link_regions_to_news_entry(entry.id, region_roles, db)
                    regions_linked += len(region_roles)
            except Exception:
                logger.exception(
                    "Region persistence failed for an entry; leaving it without regions"
                )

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
        "Classified %d entries (%s%suntagged: %d, rejected: %d); "
        "linked %d entities, %d regions",
        len(entries),
        breakdown,
        ", " if breakdown else "",
        untagged_count,
        rejected_count,
        entities_linked,
        regions_linked,
    )
