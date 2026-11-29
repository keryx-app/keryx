"""LLM-based tag classification for newly-ingested news entries: loads the
entries and vocabularies, calls `classifier.classify_titles` in chunks, cleans
the output and stores each entry's tag, entities, regions and status.

Called from the Inngest function in `api.inngest.functions` -- classification
runs as a decoupled background job, not inline with the `/admin/ingest`
request."""

import logging
from collections import Counter
from itertools import batched

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.news.crud.entries import (
    select_news_entries_by_ids,
    set_news_entries_classification_status,
)
from api.domains.news.crud.entry_entities import (
    link_entities_to_news_entry,
    select_entity_names_by_link_count,
)
from api.domains.news.crud.entry_regions import link_regions_to_news_entry
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.service.tagging.classifier import (
    MAX_ENTITIES_PER_ARTICLE,
    MAX_REGIONS_PER_ARTICLE,
    MODEL_NAME,
    RegionTag,
    classify_titles,
)
from api.domains.taxonomy.service.entities import ensure_entities
from api.domains.taxonomy.service.regions import list_regions
from api.domains.taxonomy.service.tags import list_tag_categories, list_tags
from infrastructure.models.news import ClassificationStatus, RegionKind, RegionRole

logger = logging.getLogger(__name__)


_ENTITY_VOCAB_LIMIT = 500
"""How many known-entity names to feed the LLM as a canonical vocabulary
(most-linked first). Bounds prompt growth as the `entities` table grows
while still anchoring the model to the entities that carry real signal."""

"""Upper bound on entities persisted per article. The LLM is asked for at
most this many; `_clean_entity_names` enforces it defensively."""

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
article's response now also carries up to `MAX_ENTITIES_PER_ARTICLE`
short strings, roughly doubling the per-article token cost, so the batch
size is halved to keep the expected response inside the same budget."""

"""Cap on how much of each article's extracted `content`
(api.domains.news.service.extraction) is included in the classification
prompt. Keeps a batch of `_MAX_ENTRIES_PER_CLASSIFICATION_CALL` articles'
total prompt size close to what it was title-only -- full article text
would otherwise dominate it."""


def _clean_entity_names(raw: list[str]) -> list[str]:
    """Normalises the LLM's raw entity strings for persistence: trims
    whitespace, drops blanks, de-duplicates case-insensitively (keeping the
    first spelling seen), and truncates to `MAX_ENTITIES_PER_ARTICLE`."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for name in raw:
        stripped = name.strip()
        key = stripped.casefold()
        if not stripped or key in seen:
            continue
        seen.add(key)
        cleaned.append(stripped)
        if len(cleaned) == MAX_ENTITIES_PER_ARTICLE:
            break
    return cleaned


def _clean_region_tags(raw: list[RegionTag]) -> list[RegionTag]:
    """Normalises the LLM's raw region tags for persistence: drops repeat
    region names (keeping the first-seen role for that name), and truncates
    to `MAX_REGIONS_PER_ARTICLE`."""
    cleaned: list[RegionTag] = []
    seen: set[str] = set()
    for region_tag in raw:
        if region_tag.name in seen:
            continue
        seen.add(region_tag.name)
        cleaned.append(region_tag)
        if len(cleaned) == MAX_REGIONS_PER_ARTICLE:
            break
    return cleaned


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

    tags = await list_tags(db)
    if not tags:
        logger.info(
            "No tags configured; skipping classification for %d entries",
            len(entry_ids),
        )
        return

    entries = await select_news_entries_by_ids(entry_ids, db)
    if not entries:
        return

    categories = await list_tag_categories(db)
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
            for region in await list_regions(db)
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
                chunk_ids, ClassificationStatus.FAILED, MODEL_NAME, db
            )
            continue

        # Default every entry in this chunk to FAILED before processing
        # individual results below -- covers an LLM response that never
        # mentions a given entry's index at all, or references an
        # out-of-range one, neither of which can otherwise be tied back to
        # a specific entry. Entries the loop below successfully processes
        # overwrite this with their real outcome.
        await set_news_entries_classification_status(
            chunk_ids, ClassificationStatus.FAILED, MODEL_NAME, db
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
                    [entry.id], ClassificationStatus.UNCATEGORIZED, MODEL_NAME, db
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
                    id_map = await ensure_entities(names, db)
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
                    [entry.id], ClassificationStatus.UNCATEGORIZED, MODEL_NAME, db
                )
                continue

            tag = tags_by_title.get(article.tag)
            if tag is None:
                logger.warning("LLM returned unknown tag %r; skipping", article.tag)
                continue

            await set_news_entry_tag(entry.id, tag.id, db)
            await set_news_entries_classification_status(
                [entry.id], ClassificationStatus.CLASSIFIED, MODEL_NAME, db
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
