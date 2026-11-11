"""Shared story candidates for the Briefing (KER-173).

Recomputed once per ingest run, for every user at once, by
`compute_story_candidates` (called from `process-ingested-entries` in
api.inngest.functions). This module is the source of truth for the rules
below; the constants are starting values, to be tuned on real days.

A *story* is a news group, or a standalone entry (a story of 1), with at
least one entry dated in the last `CANDIDATE_WINDOW_HOURS`.

Importance:

    importance = min(1, log2(1 + publishers) / log2(1 + Pq))

- `publishers`: distinct news sources across every entry of the candidate,
  not articles.
- `Pq`: the `IMPORTANCE_PERCENTILE`-th percentile of per-story publisher
  counts over the last `IMPORTANCE_WINDOW_DAYS`, never below
  `MIN_IMPORTANCE_REFERENCE`, so a quiet fortnight can't make every
  2-source story "big".

`Pq` comes from per-story publisher counts of entries in the
`IMPORTANCE_WINDOW_DAYS` window, while a candidate's `publisher_count`
covers all entries of its stories, merged across tags -- so a big merged
candidate can exceed `Pq`, and is capped at importance 1.

Cross-tag merge: grouping only compares entries that share a tag, so one
event can become several groups (Politics, Economy, ...). Stories with
*different* tags whose embedding centroids have cosine similarity
>= `MERGE_SIMILARITY_THRESHOLD` become one candidate. Merging is transitive
(union-find), so a chain A~B~C is one candidate even if A and C aren't
similar, and it can end up holding two same-tag stories through a third.
Same-tag stories are never merged directly here -- that's grouping's job --
and a story without any embedding is never merged. The representative is
the member with the most publishers of its own, ties broken by `item_id`.

A candidate is `also_only` when every entry is from a paywalled source, or
no entry has readable text. The Briefing can then only show its headline.
"""

import asyncio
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
)

CANDIDATE_WINDOW_HOURS = 72
IMPORTANCE_WINDOW_DAYS = 14
IMPORTANCE_PERCENTILE = 99
MIN_IMPORTANCE_REFERENCE = 3.0
MERGE_SIMILARITY_THRESHOLD = 0.85
# Rows of the similarity matrix computed at once, so the merge never holds
# the full n x n matrix in memory.
_MERGE_BLOCK_ROWS = 1024


# eq=False: numpy arrays break the generated __eq__.
@dataclass(frozen=True, eq=False)
class Story:
    item_id: str
    tag_id: str
    source_ids: frozenset[str]
    all_paywalled: bool
    any_content: bool
    earliest_entry_at: datetime
    latest_entry_at: datetime
    centroid: np.ndarray | None  # float32, 1-D


def build_stories(rows: list[StoryEntryRow]) -> list[Story]:
    """Aggregates per-entry rows into one `Story` per `item_id`, sorted by
    `item_id`. The centroid is the mean of the entries' embeddings, or None
    when no entry has one."""
    by_item: dict[str, list[StoryEntryRow]] = defaultdict(list)
    for row in rows:
        by_item[row.item_id].append(row)

    stories = []
    for item_id, entries in sorted(by_item.items()):
        embeddings = [e.embedding for e in entries if e.embedding]
        centroid = (
            np.mean(np.asarray(embeddings, dtype=np.float32), axis=0)
            if embeddings
            else None
        )
        stories.append(
            Story(
                item_id=item_id,
                tag_id=entries[0].tag_id,
                source_ids=frozenset(e.source_id for e in entries),
                all_paywalled=all(e.is_paywalled for e in entries),
                any_content=any(e.has_content for e in entries),
                earliest_entry_at=min(e.date for e in entries),
                latest_entry_at=max(e.date for e in entries),
                centroid=centroid,
            )
        )
    return stories


def compute_importance_reference(publisher_counts: list[int]) -> float:
    """`Pq`: the `IMPORTANCE_PERCENTILE`-th percentile of `publisher_counts`,
    never below `MIN_IMPORTANCE_REFERENCE`."""
    if not publisher_counts:
        return MIN_IMPORTANCE_REFERENCE
    percentile = float(np.percentile(publisher_counts, IMPORTANCE_PERCENTILE))
    return max(MIN_IMPORTANCE_REFERENCE, percentile)


def compute_importance(publishers: int, reference: float) -> float:
    return min(1.0, math.log2(1 + publishers) / math.log2(1 + reference))


def merge_across_tags(stories: list[Story]) -> dict[str, str]:
    """Maps every story's `item_id` to its candidate's representative
    `item_id`. See the module docstring for the rules."""
    parent = list(range(len(stories)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    indexed = [i for i, s in enumerate(stories) if s.centroid is not None]
    if len(indexed) > 1:
        matrix = np.asarray([stories[i].centroid for i in indexed], dtype=np.float32)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0.0] = 1.0
        unit = matrix / norms
        _, tag_codes = np.unique(
            [stories[i].tag_id for i in indexed], return_inverse=True
        )
        columns = np.arange(len(indexed))
        # Row blocks keep memory at block x n instead of n x n.
        for start in range(0, len(indexed), _MERGE_BLOCK_ROWS):
            stop = min(start + _MERGE_BLOCK_ROWS, len(indexed))
            sims = unit[start:stop] @ unit.T
            mergeable = (
                (sims >= MERGE_SIMILARITY_THRESHOLD)
                & (tag_codes[start:stop, None] != tag_codes[None, :])
                & (columns[None, :] > np.arange(start, stop)[:, None])
            )
            rows, cols = np.nonzero(mergeable)
            for a, b in zip((rows + start).tolist(), cols.tolist(), strict=True):
                root_a, root_b = find(indexed[a]), find(indexed[b])
                if root_a != root_b:
                    parent[root_b] = root_a

    components: dict[int, list[Story]] = defaultdict(list)
    for i, s in enumerate(stories):
        components[find(i)].append(s)

    mapping = {}
    for members in components.values():
        representative = min(members, key=lambda s: (-len(s.source_ids), s.item_id))
        for s in members:
            mapping[s.item_id] = representative.item_id
    return mapping


def build_story_candidates(
    stories: list[Story], reference: float
) -> list[StoryCandidateRow]:
    """One row per story, sorted by `item_id`, carrying its candidate's
    shared publisher count, importance, `also_only` flag and date range."""
    mapping = merge_across_tags(stories)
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


def _build_candidates(
    entries: list[StoryEntryRow], reference: float
) -> list[StoryCandidateRow]:
    return build_story_candidates(build_stories(entries), reference)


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
    # CPU-bound (numpy over every active story): keep it off the event loop.
    candidates = await asyncio.to_thread(_build_candidates, entries, reference)
    await replace_story_candidates(candidates, now, db)
    return len(candidates)
