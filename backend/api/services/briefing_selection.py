"""Briefing selection (KER-175): which of a reader's story candidates go into
their Briefing, in which tier and at which position.

A pure function over plain data. No I/O, and no LLM picks or orders stories.
KER-176 builds the input (one `CandidateScore` per candidate in the reader's
pool: not muted, not shown in their previous briefing) and stores the output.
This docstring is the source of truth for the rules; the constants are
starting values, to be tuned on real days (KER-181 replays past briefings
with other `SelectionThresholds`).

    affinity   = the reader's best entry affinity over the candidate's
                 articles (api.crud.news_scoring.build_affinity_expression)
    explicit   = that same article's affinity without the learned entity
                 signal (build_explicit_affinity_expression): only what the
                 reader set themselves
    importance = from distinct publishers (api.services.story_candidates)
    combined   = affinity + W_IMPORTANCE * importance

Tiers are filled in this order, and a candidate lands in at most one:

    lead   = top LEAD_SIZE by combined,
             where importance >= LEAD_MIN_IMPORTANCE and explicit > 0.
             If that is empty: top LEAD_SIZE by importance,
             where importance >= LEAD_MIN_IMPORTANCE (covers new readers,
             whose explicit affinity is 0 for everything, whatever their
             learned signal).
    topics = top TOPICS_SIZE of the rest by affinity,
             where affinity >= TOPICS_MIN_AFFINITY.
    world  = top WORLD_SIZE of the rest by importance,
             where importance >= WORLD_MIN_IMPORTANCE, at most 1 per tag.
    also   = top ALSO_MAX of the rest by combined.
    none   = top NONE_MAX of what's left by combined, kept for replay only.

- The input is one `CandidateScore` per candidate, carrying the representative
  story's `tag_id` (the tag the world tier's "at most 1 per tag" rule uses).
  Duplicate `candidate_id`s raise `ValueError`.
- `also_only` candidates (every source paywalled, or no readable text) can
  only land in also or none.
- Ties break on the newest article first, then on `candidate_id`.
- Positions are 1-based across lead, topics, world and also. none has none.

Why lines (shown when a reader expands an item; also and none have none):

- lead / topics with matches: "Matched: <parts>." with parts
  "<tag> (Priority)", "<region> (a region you follow)", "you follow
  <entity>", in that order, ", and " before the last; plus
  " Only one source so far." for a single-source story.
- lead with no matches but positive explicit affinity: "Picked by what you
  follow."
- lead with no matches and no explicit affinity (the fallback for new
  readers):
  "Shown because it is one of the biggest stories today, covered by <n>
  sources. It is outside your topics."
- topics with no matches: "Picked by what you follow."
- world: the same big-story sentence, or, when something matched,
  "Matched: <parts>. It also ranks among the biggest stories today."
"""

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from infrastructure.models.briefing import BriefingTier

W_IMPORTANCE = 2.0
LEAD_SIZE = 2
LEAD_MIN_IMPORTANCE = 0.5
TOPICS_SIZE = 5
TOPICS_MIN_AFFINITY = 1.0
WORLD_SIZE = 4
WORLD_MIN_IMPORTANCE = 0.7
ALSO_MAX = 5
NONE_MAX = 50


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
class SelectionThresholds:
    w_importance: float = W_IMPORTANCE
    lead_size: int = LEAD_SIZE
    lead_min_importance: float = LEAD_MIN_IMPORTANCE
    topics_size: int = TOPICS_SIZE
    topics_min_affinity: float = TOPICS_MIN_AFFINITY
    world_size: int = WORLD_SIZE
    world_min_importance: float = WORLD_MIN_IMPORTANCE
    also_max: int = ALSO_MAX
    none_max: int = NONE_MAX


DEFAULT_THRESHOLDS = SelectionThresholds()


@dataclass(frozen=True)
class SelectedItem:
    candidate_id: str
    tier: BriefingTier
    position: int | None
    affinity: float
    importance: float
    why: str | None


def _source_count(n: int) -> str:
    return f"{n} source" if n == 1 else f"{n} sources"


def _matched_sentence(matched: Matched) -> str | None:
    parts = (
        [f"{tag} (Priority)" for tag in matched.tags]
        + [f"{region} (a region you follow)" for region in matched.regions]
        + [f"you follow {entity}" for entity in matched.entities]
    )
    if not parts:
        return None
    if len(parts) == 1:
        return f"Matched: {parts[0]}."
    return f"Matched: {', '.join(parts[:-1])}, and {parts[-1]}."


def _big_story_sentence(candidate: CandidateScore) -> str:
    return (
        "Shown because it is one of the biggest stories today, covered by "
        f"{_source_count(candidate.publisher_count)}. It is outside your topics."
    )


def explain_selection(candidate: CandidateScore, tier: BriefingTier) -> str | None:
    """The "why" line shown when a reader expands a briefing item. See the
    module docstring. Also and none items aren't expandable, so they get
    None."""
    if tier in (BriefingTier.ALSO, BriefingTier.NONE):
        return None
    matched = _matched_sentence(candidate.matched)
    if tier == BriefingTier.WORLD:
        if matched is None:
            return _big_story_sentence(candidate)
        return f"{matched} It also ranks among the biggest stories today."
    if matched is None:
        if tier == BriefingTier.LEAD and candidate.explicit_affinity <= 0:
            return _big_story_sentence(candidate)
        return "Picked by what you follow."
    if candidate.publisher_count == 1:
        return f"{matched} Only one source so far."
    return matched


def _ranked(
    candidates: Sequence[CandidateScore], score: Callable[[CandidateScore], float]
) -> list[CandidateScore]:
    """Highest `score` first, then the newest article, then `candidate_id`."""
    return sorted(
        candidates,
        key=lambda c: (-score(c), -c.latest_entry_at.timestamp(), c.candidate_id),
    )


def _take(
    candidates: Sequence[CandidateScore],
    score: Callable[[CandidateScore], float],
    eligible: Callable[[CandidateScore], bool],
    limit: int,
) -> list[CandidateScore]:
    return [c for c in _ranked(candidates, score) if eligible(c)][:limit]


def _without(
    candidates: Sequence[CandidateScore], taken: Sequence[CandidateScore]
) -> list[CandidateScore]:
    taken_ids = {c.candidate_id for c in taken}
    return [c for c in candidates if c.candidate_id not in taken_ids]


def _take_world(
    candidates: Sequence[CandidateScore], thresholds: SelectionThresholds
) -> list[CandidateScore]:
    picked: list[CandidateScore] = []
    used_tags: set[str] = set()
    for c in _ranked(candidates, lambda c: c.importance):
        if len(picked) == thresholds.world_size:
            break
        if (
            not c.also_only
            and c.importance >= thresholds.world_min_importance
            and c.tag_id not in used_tags
        ):
            picked.append(c)
            used_tags.add(c.tag_id)
    return picked


def select_briefing(
    candidates: Sequence[CandidateScore],
    thresholds: SelectionThresholds = DEFAULT_THRESHOLDS,
) -> list[SelectedItem]:
    """See the module docstring for the rules. Returns lead, topics, world
    and also in position order, then none in rank order."""
    duplicates = sorted(
        cid
        for cid, count in Counter(c.candidate_id for c in candidates).items()
        if count > 1
    )
    if duplicates:
        raise ValueError(f"Duplicate candidate_id(s): {', '.join(duplicates)}")

    t = thresholds

    def combined(c: CandidateScore) -> float:
        return c.affinity + t.w_importance * c.importance

    def importance(c: CandidateScore) -> float:
        return c.importance

    def affinity(c: CandidateScore) -> float:
        return c.affinity

    remaining = list(candidates)

    lead = _take(
        remaining,
        combined,
        lambda c: (
            not c.also_only
            and c.importance >= t.lead_min_importance
            and c.explicit_affinity > 0
        ),
        t.lead_size,
    )
    if not lead:
        lead = _take(
            remaining,
            importance,
            lambda c: not c.also_only and c.importance >= t.lead_min_importance,
            t.lead_size,
        )
    remaining = _without(remaining, lead)

    topics = _take(
        remaining,
        affinity,
        lambda c: not c.also_only and c.affinity >= t.topics_min_affinity,
        t.topics_size,
    )
    remaining = _without(remaining, topics)

    world = _take_world(remaining, t)
    remaining = _without(remaining, world)

    also = _take(remaining, combined, lambda c: True, t.also_max)
    remaining = _without(remaining, also)

    unpicked = _ranked(remaining, combined)[: t.none_max]

    items: list[SelectedItem] = []
    position = 0
    for tier, group in (
        (BriefingTier.LEAD, lead),
        (BriefingTier.TOPICS, topics),
        (BriefingTier.WORLD, world),
        (BriefingTier.ALSO, also),
    ):
        for c in group:
            position += 1
            items.append(
                SelectedItem(
                    candidate_id=c.candidate_id,
                    tier=tier,
                    position=position,
                    affinity=c.affinity,
                    importance=c.importance,
                    why=explain_selection(c, tier),
                )
            )
    items.extend(
        SelectedItem(
            candidate_id=c.candidate_id,
            tier=BriefingTier.NONE,
            position=None,
            affinity=c.affinity,
            importance=c.importance,
            why=explain_selection(c, BriefingTier.NONE),
        )
        for c in unpicked
    )
    return items
