"""Shared story candidates for Top stories (KER-173, KER-215, KER-226).

`api.domains.ranking.service.top_stories.compute_top_story_candidates` builds one set
per
period on each ingest run from the rules here. This module is the source of
truth for them; the constants are starting values, to be tuned on real days.

Each story's updates with an entry in the period are merged into one
candidate (`build_story_candidates`): the update with the most publishers of
its own represents it (ties broken by `item_id`), and the candidate's
publisher count, importance, `also_only` and date range cover all of them.
Story matching (`api.domains.stories.service.grouping`) already joins the same event
across
tags, so there's no separate embedding merge.

Importance:

    importance(p) = min(1, log2(1 + p) / log2(1 + Pq))

- `p`: the candidate's distinct news sources, not articles.
- `Pq`: the `IMPORTANCE_PERCENTILE`-th percentile of per-update publisher
  counts over the last `IMPORTANCE_WINDOW_DAYS`, never below
  `MIN_IMPORTANCE_REFERENCE`, so a quiet fortnight can't make every
  2-source story "big".

A candidate is `also_only` when every entry is from a paywalled source, or
no entry has readable text.
"""

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

import numpy as np

from api.domains.ranking.types import StoryCandidateRow, StoryEntryRow

IMPORTANCE_WINDOW_DAYS = 14
IMPORTANCE_PERCENTILE = 99
MIN_IMPORTANCE_REFERENCE = 3.0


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
