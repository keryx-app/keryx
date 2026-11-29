"""Scoring inputs Top stories ranks with. Pure functions, no I/O.

- `group_candidates` turns a period's stored candidate rows into one
  `CandidateGroup` per candidate.
- `best_entries` picks each candidate's best article for a reader: the
  highest affinity, ties to the newer article, then to the smaller
  `entry_id`. The candidate's affinity and `explicit_affinity` (without the
  learned entity signal) come from that article.
- The combined score is `affinity + W_IMPORTANCE * importance`
  (`api.services.top_stories`).
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from api.crud.story_candidates import StoryCandidateRow
from api.crud.story_scores import EntryAffinityRow

W_IMPORTANCE = 2.0


@dataclass(frozen=True)
class Matched:
    """Display names of what made the candidate relevant to the reader:
    the positive contributors to its affinity."""

    tags: tuple[str, ...] = ()
    regions: tuple[str, ...] = ()
    entities: tuple[str, ...] = ()


@dataclass(frozen=True)
class CandidateScore:
    candidate_id: str
    tag_id: str
    affinity: float
    explicit_affinity: float
    importance: float
    publisher_count: int
    also_only: bool
    latest_entry_at: datetime
    matched: Matched = field(default_factory=Matched)


@dataclass(frozen=True)
class CandidateGroup:
    candidate_id: str
    item_ids: tuple[str, ...]
    tag_ids: frozenset[str]
    representative_tag_id: str
    publisher_count: int
    importance: float
    also_only: bool
    earliest_entry_at: datetime
    latest_entry_at: datetime
    # The candidate's story; empty means the candidate stands alone.
    story_id: str = ""

    @property
    def story_key(self) -> str:
        return self.story_id or self.candidate_id


def group_candidates(rows: list[StoryCandidateRow]) -> dict[str, CandidateGroup]:
    """One group per `candidate_id`. Candidate-level fields are the same on
    every row of a candidate; they are read from the representative's row
    (`item_id == candidate_id`), or the first row if it's missing. Repeated
    rows for the same story collapse to one
    `item_id`. Defensive only: a period's set has one row per `item_id`, so
    rows don't repeat in practice."""
    members: dict[str, list[StoryCandidateRow]] = defaultdict(list)
    for row in rows:
        members[row.candidate_id].append(row)
    groups = {}
    for candidate_id, group_rows in members.items():
        rep = next((r for r in group_rows if r.item_id == candidate_id), group_rows[0])
        groups[candidate_id] = CandidateGroup(
            candidate_id=candidate_id,
            story_id=rep.story_id,
            item_ids=tuple(sorted({r.item_id for r in group_rows})),
            tag_ids=frozenset(r.tag_id for r in group_rows),
            representative_tag_id=rep.tag_id,
            publisher_count=rep.publisher_count,
            importance=rep.importance,
            also_only=rep.also_only,
            earliest_entry_at=rep.earliest_entry_at,
            latest_entry_at=rep.latest_entry_at,
        )
    return groups


def _better(a: EntryAffinityRow, b: EntryAffinityRow) -> bool:
    if (a.affinity, a.date) != (b.affinity, b.date):
        return (a.affinity, a.date) > (b.affinity, b.date)
    return a.entry_id < b.entry_id


def best_entries(
    groups: dict[str, CandidateGroup], affinities: list[EntryAffinityRow]
) -> dict[str, EntryAffinityRow]:
    """The highest-affinity article of each candidate, keyed by
    `candidate_id`. Articles of stories that aren't candidates are ignored.
    An article listed twice (same `entry_id`) can't beat itself, so
    duplicates are harmless."""
    candidate_of = {
        item_id: group.candidate_id
        for group in groups.values()
        for item_id in group.item_ids
    }
    best: dict[str, EntryAffinityRow] = {}
    for row in affinities:
        candidate_id = candidate_of.get(row.item_id)
        if candidate_id is None:
            continue
        current = best.get(candidate_id)
        if current is None or _better(row, current):
            best[candidate_id] = row
    return best
