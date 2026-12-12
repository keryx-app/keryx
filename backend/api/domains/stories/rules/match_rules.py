"""Which matched stories a new article really belongs to (KER-290). Pure
functions, no I/O.

Story matching finds candidate stories by embedding: every story holding an
article that scores at least the similarity cutoff against the new one. At
that cutoff the embeddings measure topic, not event, so a story could chain
from a CEO scandal to market wraps to a central bank's rate hike, one close
neighbour at a time. A Claude call now decides which candidates cover the
same story as the article (`api.domains.stories.service.grouping`).

- `top_candidates` keeps the `MAX_CANDIDATES` stories with the best-scoring
  matched article, best first.
- `build_match_prompt` shows the article and each candidate, labelled `S1`,
  `S2`, ..., by its title and its latest update headlines.
- `read_match_decision` reads the answer defensively: unknown labels are
  ignored, repeats count once, and no answer means no story. The article
  then stays a story of its own: a missed join is cheaper than a wrong
  merge.
"""

from pydantic import BaseModel

from api.domains.stories.types import MatchCandidateItem, MatchedStoryItem

MAX_CANDIDATES = 5
UPDATES_PER_CANDIDATE = 3
SUMMARY_CHARS = 400


class MatchDecision(BaseModel):
    stories: list[str]


def top_candidates(
    stories: list[MatchedStoryItem], scores: dict[str, float]
) -> list[MatchedStoryItem]:
    """`stories` ranked by their best-scoring matched article, best first,
    cut to `MAX_CANDIDATES`. Ties go to the older story."""

    def best(story: MatchedStoryItem) -> float:
        return max((scores.get(e, 0.0) for e in story.matched_entry_ids), default=0.0)

    ranked = sorted(stories, key=lambda s: (-best(s), s.created_at, s.id))
    return ranked[:MAX_CANDIDATES]


def build_match_prompt(
    title: str, summary: str | None, candidates: list[MatchCandidateItem]
) -> str:
    lines = ["New article:", title]
    excerpt = (summary or "").strip()[:SUMMARY_CHARS]
    if excerpt:
        lines.append(excerpt)
    lines.append("")
    lines.append("Candidate stories:")
    for index, candidate in enumerate(candidates, start=1):
        name = candidate.title or (candidate.update_headlines or ["(untitled)"])[0]
        lines.append(f"S{index}: {name}")
        lines.extend(
            f"  - {headline}"
            for headline in candidate.update_headlines[:UPDATES_PER_CANDIDATE]
        )
    return "\n".join(lines)


def read_match_decision(
    candidates: list[MatchCandidateItem], decision: MatchDecision
) -> list[str]:
    """The ids of the candidate stories the answer confirmed, in label
    order."""
    labels = {f"S{i}": c.story_id for i, c in enumerate(candidates, start=1)}
    confirmed: list[str] = []
    for label in decision.stories:
        story_id = labels.get(label.strip().upper())
        if story_id is not None and story_id not in confirmed:
            confirmed.append(story_id)
    return [c.story_id for c in candidates if c.story_id in confirmed]
