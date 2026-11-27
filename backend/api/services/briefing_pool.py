"""A reader's briefing pool (KER-176): turns the shared story candidates and
the reader's per-article affinities into the `CandidateScore`s that
`api.services.briefing_selection.select_briefing` picks from. Pure functions,
no I/O; `api.services.briefings` loads the inputs and stores the result.

- Window: a draft starts at the reader's latest open, or FIRST_WINDOW_HOURS
  before now if they never opened one, never earlier than
  CANDIDATE_WINDOW_HOURS before now. A candidate is in the window when
  `latest_entry_at >= window_start` and `earliest_entry_at <= window_end`.
- Candidate affinity is the max over its articles. Ties break on the newer
  article, then on the smaller `entry_id`. `matched` and `explicit_affinity`
  (the affinity without the learned signal) come from that same article.
- Dropped: a candidate with any muted tag; a candidate with any update in
  `muted_item_ids` (updates with an article carrying an entity the reader
  muted); and a candidate holding an update shown in the previous briefing
  (KER-226). A story comes back only with a *new* update: more outlets
  covering the same development never bring it back.
- One item per story: of the candidates left for a story, the one with the
  highest importance stays (ties: the newer latest article, then the
  smaller `candidate_id`).
- `is_new` (the dot): the candidate's earliest article is inside the window.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from api.crud.briefing_scores import EntryAffinityRow, EntryMatchRow
from api.crud.briefings import BriefingItemRow
from api.crud.story_candidates import StoryCandidateRow
from api.services.briefing_selection import CandidateScore, Matched, SelectedItem
from api.services.story_candidates import CANDIDATE_WINDOW_HOURS

FIRST_WINDOW_HOURS = 24


def compute_draft_window_start(
    last_opened_at: datetime | None, now: datetime
) -> datetime:
    start = last_opened_at or now - timedelta(hours=FIRST_WINDOW_HOURS)
    return max(start, now - timedelta(hours=CANDIDATE_WINDOW_HOURS))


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
    `item_id`. Defensive only: `story_candidates` has `item_id` as its
    primary key, so rows don't repeat in practice."""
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


@dataclass(frozen=True)
class ShownItem:
    merged_item_ids: frozenset[str]


@dataclass(frozen=True)
class PoolCandidate:
    score: CandidateScore
    merged_item_ids: tuple[str, ...]
    is_new: bool


def _more_important(a: CandidateGroup, b: CandidateGroup) -> bool:
    if (a.importance, a.latest_entry_at) != (b.importance, b.latest_entry_at):
        return (a.importance, a.latest_entry_at) > (b.importance, b.latest_entry_at)
    return a.candidate_id < b.candidate_id


def _matched(facts: EntryMatchRow | None) -> Matched:
    if facts is None:
        return Matched()
    return Matched(
        tags=tuple(facts.tags),
        regions=tuple(facts.regions),
        entities=tuple(facts.entities),
    )


def build_pool(
    groups: dict[str, CandidateGroup],
    best: dict[str, EntryAffinityRow],
    matches: dict[str, EntryMatchRow],
    muted_tag_ids: set[str],
    shown: list[ShownItem],
    window_start: datetime,
    window_end: datetime,
    *,
    muted_item_ids: frozenset[str] | set[str] = frozenset(),
) -> list[PoolCandidate]:
    """See the module docstring. Sorted by `candidate_id`."""
    shown_ids = frozenset().union(*(s.merged_item_ids for s in shown))
    per_story: dict[str, CandidateGroup] = {}
    for group in groups.values():
        if group.tag_ids & muted_tag_ids:
            continue
        if muted_item_ids.intersection(group.item_ids):
            continue
        if group.latest_entry_at < window_start or group.earliest_entry_at > window_end:
            continue
        if shown_ids.intersection(group.item_ids):
            continue
        kept = per_story.get(group.story_key)
        if kept is None or _more_important(group, kept):
            per_story[group.story_key] = group

    pool = []
    for group in sorted(per_story.values(), key=lambda g: g.candidate_id):
        entry = best.get(group.candidate_id)
        pool.append(
            PoolCandidate(
                score=CandidateScore(
                    candidate_id=group.candidate_id,
                    tag_id=group.representative_tag_id,
                    affinity=entry.affinity if entry else 0.0,
                    explicit_affinity=entry.explicit_affinity if entry else 0.0,
                    importance=group.importance,
                    publisher_count=group.publisher_count,
                    also_only=group.also_only,
                    latest_entry_at=group.latest_entry_at,
                    matched=_matched(matches.get(entry.entry_id) if entry else None),
                ),
                merged_item_ids=group.item_ids,
                is_new=group.earliest_entry_at >= window_start,
            )
        )
    return pool


def to_briefing_items(
    pool: list[PoolCandidate], selected: list[SelectedItem]
) -> list[BriefingItemRow]:
    by_id = {candidate.score.candidate_id: candidate for candidate in pool}
    items = []
    for item in selected:
        candidate = by_id[item.candidate_id]
        matched = candidate.score.matched
        items.append(
            BriefingItemRow(
                candidate_id=item.candidate_id,
                merged_item_ids=list(candidate.merged_item_ids),
                tier=item.tier,
                position=item.position,
                affinity=item.affinity,
                importance=item.importance,
                publisher_count=candidate.score.publisher_count,
                matched={
                    "tags": list(matched.tags),
                    "regions": list(matched.regions),
                    "entities": list(matched.entities),
                },
                why=item.why,
                is_new=candidate.is_new,
            )
        )
    return items
