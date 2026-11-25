"""Top stories: a reader's ranked stories for the past day, week or month,
ranked from scratch for that window. Computed on request; no new tables or
background jobs.

Pipeline (`get_top_stories`, KER-204):

1. The importance reference, built as `compute_story_candidates` builds it.
2. Every story active in the window (`select_story_entries`), merged across
   tags into candidates with `build_story_candidates`, off the event loop.
3. Each candidate's affinity: its best article's, as in the Briefing pool
   (`best_entries`). A candidate with an article carrying an entity the
   reader muted is dropped, as in the Briefing.
4. `rank_top_stories` (KER-202, rules below).
5. The winners' articles, regions, texts and `Matched` facts are loaded and
   assembled into `TopStoryItem`s (`assemble_top_story_items`). `Matched`
   is loaded after ranking because ranking doesn't use it, and the window
   can hold far more candidates than are shown.

Ranking (KER-202) is a pure function over plain data. No I/O, and no LLM
picks or orders stories. The rules:

- Week and month keep only candidates covered by MIN_PUBLISHERS (2) or more
  publishers. Day keeps everything.
- A candidate carrying any topic the reader has muted is dropped.
- score = affinity + W_IMPORTANCE * importance, the Briefing Lead tier's
  combined score (api.services.briefing_selection). A reader with no
  preferences has affinity 0 everywhere, so importance alone decides.
- Highest score first. Ties go to the newest article, then to
  `candidate_id`, so the order is stable.
- The top PERIOD_LIMITS[period] are returned, each with a 1-based `rank`.
"""

import asyncio
import logging
import time
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.briefing_articles import (
    RegionChipRow,
    StoryArticleRow,
    select_story_articles,
    select_subject_regions,
)
from api.crud.briefing_scores import (
    EntryAffinityRow,
    EntryMatchRow,
    select_active_entry_affinities,
    select_entry_match_facts,
    select_item_ids_with_entities,
)
from api.crud.entity_preferences import select_muted_entity_ids
from api.crud.story_candidates import (
    StoryCandidateRow,
    StoryEntryRow,
    select_story_entries,
    select_story_publisher_counts,
)
from api.crud.story_texts import StoryTextRow, select_story_texts
from api.crud.users import select_muted_tag_ids
from api.services.briefing_pool import CandidateGroup, best_entries, group_candidates
from api.services.briefing_selection import W_IMPORTANCE, CandidateScore, Matched
from api.services.briefing_view import (
    BriefingArticle,
    MatchedView,
    RegionChip,
    TagChip,
    publisher_names,
    region_chips,
    representative_article,
    tag_chips,
)
from api.services.story_candidates import (
    IMPORTANCE_WINDOW_DAYS,
    build_stories,
    build_story_candidates,
    compute_importance_reference,
)

logger = logging.getLogger(__name__)


class Period(StrEnum):
    DAY = "day"
    WEEK = "week"
    MONTH = "month"


PERIOD_WINDOWS: dict[Period, timedelta] = {
    Period.DAY: timedelta(hours=24),
    Period.WEEK: timedelta(days=7),
    Period.MONTH: timedelta(days=30),
}

PERIOD_LIMITS: dict[Period, int] = {
    Period.DAY: 10,
    Period.WEEK: 15,
    Period.MONTH: 20,
}

MIN_PUBLISHERS = 2
"""Week and month drop stories with fewer publishers than this."""


@dataclass(frozen=True)
class TopStoryCandidate:
    """A story candidate scored for one reader. `score.tag_id` is the
    representative tag; `tag_ids` holds every tag across the merged stories,
    which the muted-topic rule checks."""

    score: CandidateScore
    tag_ids: frozenset[str]


@dataclass(frozen=True)
class RankedStory:
    candidate: TopStoryCandidate
    rank: int
    score: float

    @property
    def candidate_id(self) -> str:
        return self.candidate.score.candidate_id

    @property
    def matched(self) -> Matched:
        return self.candidate.score.matched


def _combined(score: CandidateScore) -> float:
    return score.affinity + W_IMPORTANCE * score.importance


def _eligible(
    candidate: TopStoryCandidate, period: Period, muted_tag_ids: set[str]
) -> bool:
    if candidate.tag_ids & muted_tag_ids:
        return False
    return period == Period.DAY or candidate.score.publisher_count >= MIN_PUBLISHERS


def rank_top_stories(
    candidates: Sequence[TopStoryCandidate],
    period: Period,
    *,
    muted_tag_ids: set[str],
) -> list[RankedStory]:
    """See the module docstring for the rules. Duplicate `candidate_id`s
    raise `ValueError`."""
    duplicates = sorted(
        cid
        for cid, count in Counter(c.score.candidate_id for c in candidates).items()
        if count > 1
    )
    if duplicates:
        raise ValueError(f"Duplicate candidate_id(s): {', '.join(duplicates)}")

    kept = [c for c in candidates if _eligible(c, period, muted_tag_ids)]
    ordered = sorted(
        kept,
        key=lambda c: (
            -_combined(c.score),
            -c.score.latest_entry_at.timestamp(),
            c.score.candidate_id,
        ),
    )
    return [
        RankedStory(candidate=c, rank=position, score=_combined(c.score))
        for position, c in enumerate(ordered[: PERIOD_LIMITS[period]], start=1)
    ]


MAX_ARTICLES = 10


def build_top_story_candidates(
    groups: dict[str, CandidateGroup],
    best: dict[str, EntryAffinityRow],
    muted_item_ids: set[str],
) -> list[TopStoryCandidate]:
    """One `TopStoryCandidate` per group, by `candidate_id`, scored with its
    best article's affinity (0 when it has none). Groups holding a story in
    `muted_item_ids` are left out. `matched` is left empty: see the module
    docstring."""
    candidates = []
    for group in sorted(groups.values(), key=lambda g: g.candidate_id):
        if muted_item_ids.intersection(group.item_ids):
            continue
        entry = best.get(group.candidate_id)
        candidates.append(
            TopStoryCandidate(
                score=CandidateScore(
                    candidate_id=group.candidate_id,
                    tag_id=group.representative_tag_id,
                    affinity=entry.affinity if entry else 0.0,
                    explicit_affinity=entry.explicit_affinity if entry else 0.0,
                    importance=group.importance,
                    publisher_count=group.publisher_count,
                    also_only=group.also_only,
                    latest_entry_at=group.latest_entry_at,
                ),
                tag_ids=group.tag_ids,
            )
        )
    return candidates


class TopStoryItem(BaseModel):
    candidate_id: str
    rank: int
    title: str
    headline: str | None
    summary: str | None
    first_seen_at: datetime
    last_updated_at: datetime
    tags: list[TagChip]
    regions: list[RegionChip]
    matched: MatchedView
    publishers: list[str]
    publisher_count: int
    is_paywalled: bool
    representative_entry_id: str
    articles: list[BriefingArticle]


class TopStories(BaseModel):
    period: Period
    window_start: datetime
    window_end: datetime
    items: list[TopStoryItem]


def _matched_view(facts: EntryMatchRow | None) -> MatchedView:
    if facts is None:
        return MatchedView(tags=[], regions=[], entities=[])
    return MatchedView(tags=facts.tags, regions=facts.regions, entities=facts.entities)


def assemble_top_story_items(
    ranked: list[RankedStory],
    groups: dict[str, CandidateGroup],
    best: dict[str, EntryAffinityRow],
    matches: dict[str, EntryMatchRow],
    articles: list[StoryArticleRow],
    subject_regions: dict[str, list[RegionChipRow]],
    texts: dict[str, StoryTextRow],
) -> list[TopStoryItem]:
    """Keeps the order of `ranked`. Title, tags, regions, publishers and the
    representative article follow the Briefing view
    (api.services.briefing_view). `headline` and `summary` come from the
    story's text when it has a headline, otherwise both are null. At most
    MAX_ARTICLES articles, newest first. A story none of whose stories has
    articles any more is left out."""
    by_story: dict[str, list[StoryArticleRow]] = {}
    for a in articles:
        by_story.setdefault(a.item_id, []).append(a)

    items = []
    for story in ranked:
        group = groups[story.candidate_id]
        own = [a for item_id in group.item_ids for a in by_story.get(item_id, [])]
        if not own:
            continue
        own.sort(key=lambda a: (-a.date.timestamp(), a.entry_id))
        rep = representative_article(story.candidate_id, own)
        publishers, publisher_count = publisher_names(own)
        text = texts.get(story.candidate_id)
        generated = text if text is not None and text.headline is not None else None
        entry = best.get(story.candidate_id)
        items.append(
            TopStoryItem(
                candidate_id=story.candidate_id,
                rank=story.rank,
                title=rep.group_title or rep.title,
                headline=generated.headline if generated else None,
                summary=generated.summary if generated else None,
                first_seen_at=group.earliest_entry_at,
                last_updated_at=group.latest_entry_at,
                tags=tag_chips(rep, own),
                regions=region_chips(own, subject_regions),
                matched=_matched_view(matches.get(entry.entry_id) if entry else None),
                publishers=publishers,
                publisher_count=publisher_count,
                is_paywalled=all(a.is_paywalled for a in own),
                representative_entry_id=rep.entry_id,
                articles=[
                    BriefingArticle(
                        entry_id=a.entry_id,
                        title=a.title,
                        url=a.url,
                        date=a.date,
                        publisher=a.source_name,
                        is_paywalled=a.is_paywalled,
                    )
                    for a in own[:MAX_ARTICLES]
                ],
            )
        )
    return items


def _build_candidate_rows(
    entries: list[StoryEntryRow], reference: float
) -> list[StoryCandidateRow]:
    return build_story_candidates(build_stories(entries), reference)


async def get_top_stories(
    user_id: uuid.UUID,
    period: Period,
    db: AsyncSession,
    now: datetime | None = None,
) -> TopStories:
    """The reader's top stories for `period`, in a window ending `now`. See
    the module docstring. Logs how long it took, by period, so a slow Month
    shows up in production."""
    started = time.perf_counter()
    try:
        return await _compute_top_stories(user_id, period, db, now or datetime.now(UTC))
    finally:
        logger.info(
            "Top stories computed (period=%s) in %d ms",
            period.value,
            round((time.perf_counter() - started) * 1000),
        )


async def _compute_top_stories(
    user_id: uuid.UUID, period: Period, db: AsyncSession, now: datetime
) -> TopStories:
    window_start = now - PERIOD_WINDOWS[period]

    reference = compute_importance_reference(
        await select_story_publisher_counts(
            now - timedelta(days=IMPORTANCE_WINDOW_DAYS), db
        )
    )
    entries = await select_story_entries(window_start, db)
    # CPU-bound (numpy over every active story): keep it off the event loop.
    rows = await asyncio.to_thread(_build_candidate_rows, entries, reference)
    groups = group_candidates(rows)

    best = best_entries(
        groups, await select_active_entry_affinities(window_start, user_id, db)
    )
    muted_items = await select_item_ids_with_entities(
        await select_muted_entity_ids(user_id, db), db
    )
    ranked = rank_top_stories(
        build_top_story_candidates(groups, best, muted_items),
        period,
        muted_tag_ids=set(await select_muted_tag_ids(user_id, db)),
    )

    winners = [story.candidate_id for story in ranked]
    item_ids = [item_id for cid in winners for item_id in groups[cid].item_ids]
    articles = await select_story_articles(item_ids, db)
    regions = await select_subject_regions([a.entry_id for a in articles], db)
    texts = await select_story_texts(winners, db)
    matches = await select_entry_match_facts(
        [best[cid].entry_id for cid in winners if cid in best], user_id, db
    )
    return TopStories(
        period=period,
        window_start=window_start,
        window_end=now,
        items=assemble_top_story_items(
            ranked, groups, best, matches, articles, regions, texts
        ),
    )
