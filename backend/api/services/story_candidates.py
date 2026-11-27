"""Shared story candidates for the Briefing (KER-173, KER-226).

Recomputed once per ingest run, for every user at once, by
`compute_story_candidates` (called from `process-ingested-entries` in
api.inngest.functions). This module is the source of truth for the rules
below; the constants are starting values, to be tuned on real days.

A candidate is a story update with at least one entry dated in the last
`CANDIDATE_WINDOW_HOURS`. Every update is its own candidate
(`candidate_id` is its own id); the Briefing pool
(`api.services.briefing_pool`) keeps one update per story.

Importance:

    own        = importance(publishers of the update)
    story      = importance(publishers of the story's *other* updates)
    importance = min(1, own + STORY_BOOST * story)

    importance(p) = min(1, log2(1 + p) / log2(1 + Pq))

- `publishers`: distinct news sources, not articles. The update's own count
  covers its entries in the candidate window's stories; the story's other
  updates count all their articles, however old, so a small follow-up to a
  big story still ranks. A story with one update gets no boost.
- `Pq`: the `IMPORTANCE_PERCENTILE`-th percentile of per-update publisher
  counts over the last `IMPORTANCE_WINDOW_DAYS`, never below
  `MIN_IMPORTANCE_REFERENCE`, so a quiet fortnight can't make every
  2-source story "big".

A candidate is `also_only` when every entry is from a paywalled source, or
no entry has readable text. The Briefing can then only show its headline.

Top stories builds its period sets with `build_story_candidates`, which
merges every story's updates into one candidate instead: the update with
the most publishers of its own represents it (ties broken by `item_id`),
and the candidate's publisher count, importance, `also_only` and date range
cover all of them. Story matching (`api.services.grouping`) already joins
the same event across tags, so there's no separate embedding merge.
"""

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.story_candidates import (
    StoryCandidateRow,
    StoryEntryRow,
    replace_story_candidates,
    select_story_entries,
    select_story_publisher_counts,
    select_story_sources,
)

CANDIDATE_WINDOW_HOURS = 72
IMPORTANCE_WINDOW_DAYS = 14
IMPORTANCE_PERCENTILE = 99
MIN_IMPORTANCE_REFERENCE = 3.0
STORY_BOOST = 0.25


@dataclass(frozen=True)
class Story:
    """One story update, aggregated from its entries."""

    item_id: str
    story_id: str
    tag_id: str
    source_ids: frozenset[str]
    all_paywalled: bool
    any_content: bool
    earliest_entry_at: datetime
    latest_entry_at: datetime


def build_stories(rows: list[StoryEntryRow]) -> list[Story]:
    """Aggregates per-entry rows into one `Story` per `item_id`, sorted by
    `item_id`."""
    by_item: dict[str, list[StoryEntryRow]] = defaultdict(list)
    for row in rows:
        by_item[row.item_id].append(row)

    return [
        Story(
            item_id=item_id,
            story_id=entries[0].story_id,
            tag_id=entries[0].tag_id,
            source_ids=frozenset(e.source_id for e in entries),
            all_paywalled=all(e.is_paywalled for e in entries),
            any_content=any(e.has_content for e in entries),
            earliest_entry_at=min(e.date for e in entries),
            latest_entry_at=max(e.date for e in entries),
        )
        for item_id, entries in sorted(by_item.items())
    ]


def compute_importance_reference(publisher_counts: list[int]) -> float:
    """`Pq`: the `IMPORTANCE_PERCENTILE`-th percentile of `publisher_counts`,
    never below `MIN_IMPORTANCE_REFERENCE`."""
    if not publisher_counts:
        return MIN_IMPORTANCE_REFERENCE
    percentile = float(np.percentile(publisher_counts, IMPORTANCE_PERCENTILE))
    return max(MIN_IMPORTANCE_REFERENCE, percentile)


def compute_importance(publishers: int, reference: float) -> float:
    return min(1.0, math.log2(1 + publishers) / math.log2(1 + reference))


def merge_by_story(stories: list[Story]) -> dict[str, str]:
    """Maps every update's `item_id` to its story's representative: the
    update with the most publishers of its own, ties broken by `item_id`."""
    by_story: dict[str, list[Story]] = defaultdict(list)
    for s in stories:
        by_story[s.story_id].append(s)
    mapping = {}
    for members in by_story.values():
        representative = min(members, key=lambda s: (-len(s.source_ids), s.item_id))
        for s in members:
            mapping[s.item_id] = representative.item_id
    return mapping


def build_story_candidates(
    stories: list[Story], reference: float
) -> list[StoryCandidateRow]:
    """Top stories' rows: one per update, sorted by `item_id`, carrying its
    story candidate's shared publisher count, importance, `also_only` flag
    and date range (`merge_by_story`)."""
    mapping = merge_by_story(stories)
    members: dict[str, list[Story]] = defaultdict(list)
    for s in stories:
        members[mapping[s.item_id]].append(s)

    rows = []
    for candidate_id, group in members.items():
        publishers = len(frozenset().union(*(s.source_ids for s in group)))
        importance = compute_importance(publishers, reference)
        also_only = all(s.all_paywalled for s in group) or not any(
            s.any_content for s in group
        )
        earliest = min(s.earliest_entry_at for s in group)
        latest = max(s.latest_entry_at for s in group)
        rows.extend(
            StoryCandidateRow(
                item_id=s.item_id,
                story_id=s.story_id,
                candidate_id=candidate_id,
                tag_id=s.tag_id,
                publisher_count=publishers,
                importance=importance,
                also_only=also_only,
                earliest_entry_at=earliest,
                latest_entry_at=latest,
            )
            for s in group
        )
    return sorted(rows, key=lambda row: row.item_id)


def story_boost_publishers(
    update: Story, story_sources: dict[str, dict[str, frozenset[str]]]
) -> int:
    """Distinct publishers of the update's story outside the update itself."""
    others = [
        sources
        for update_id, sources in story_sources.get(update.story_id, {}).items()
        if update_id != update.item_id
    ]
    return len(frozenset().union(*others) - update.source_ids) if others else 0


def build_briefing_candidates(
    stories: list[Story],
    story_sources: dict[str, dict[str, frozenset[str]]],
    reference: float,
) -> list[StoryCandidateRow]:
    """The Briefing's rows: one candidate per update, sorted by `item_id`.
    See the module docstring for the importance."""
    rows = []
    for s in stories:
        own = compute_importance(len(s.source_ids), reference)
        boost_publishers = story_boost_publishers(s, story_sources)
        boost = (
            STORY_BOOST * compute_importance(boost_publishers, reference)
            if boost_publishers
            else 0.0
        )
        rows.append(
            StoryCandidateRow(
                item_id=s.item_id,
                story_id=s.story_id,
                candidate_id=s.item_id,
                tag_id=s.tag_id,
                publisher_count=len(s.source_ids),
                importance=min(1.0, own + boost),
                also_only=s.all_paywalled or not s.any_content,
                earliest_entry_at=s.earliest_entry_at,
                latest_entry_at=s.latest_entry_at,
            )
        )
    return sorted(rows, key=lambda row: row.item_id)


async def compute_story_candidates(now: datetime, db: AsyncSession) -> int:
    """Recomputes the shared `story_candidates` table as of `now`. Returns
    the number of rows written."""
    publisher_counts = await select_story_publisher_counts(
        now - timedelta(days=IMPORTANCE_WINDOW_DAYS), db
    )
    reference = compute_importance_reference(publisher_counts)
    entries = await select_story_entries(
        now - timedelta(hours=CANDIDATE_WINDOW_HOURS), db
    )
    stories = build_stories(entries)
    story_sources = await select_story_sources(
        sorted({s.story_id for s in stories}), db
    )
    candidates = build_briefing_candidates(stories, story_sources, reference)
    await replace_story_candidates(candidates, now, db)
    return len(candidates)
