"""Top stories (KER-202): a reader's ranked stories for the past day, week or
month, ranked from scratch for that window.

Ranking is a pure function over plain data. No I/O, and no LLM picks or
orders stories. The rules:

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

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

from api.services.briefing_selection import W_IMPORTANCE, CandidateScore, Matched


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
