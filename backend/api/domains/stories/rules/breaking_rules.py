"""Which story updates are breaking news (KER-261). Pure functions, no I/O.

Once per ingest run, `api.domains.stories.service.breaking` sends the story
updates nobody has judged yet, whose first article is under
`BREAKING_WINDOW` old, to Claude in batches. Each one is labelled `B1`,
`B2`, ... and shown with its headline, a few article titles, the story's
title and the headlines of the story's earlier updates, so Claude can tell
a new event from more of an ongoing one. Claude answers one verdict per
label.

`read_breaking_verdicts` reads that answer defensively: every update sent
gets a verdict, a missing or unknown label counts as not breaking, and only
the first verdict for a label counts.

An update is breaking for `BREAKING_WINDOW` after its first article
(`is_actively_breaking`). After that it's an ordinary update, so a breaking
badge or boost never outlives the day.
"""

from datetime import datetime, timedelta

from pydantic import BaseModel

from api.domains.stories.types import BreakingCandidateItem

BREAKING_WINDOW = timedelta(hours=24)
TITLES_PER_UPDATE = 3


class BreakingVerdict(BaseModel):
    update: str
    breaking: bool


class BreakingDecision(BaseModel):
    verdicts: list[BreakingVerdict]


def is_actively_breaking(
    is_breaking: bool, first_entry_at: datetime, now: datetime
) -> bool:
    return is_breaking and first_entry_at > now - BREAKING_WINDOW


def _name(candidate: BreakingCandidateItem) -> str:
    return candidate.headline or candidate.article_titles[0]


def build_breaking_prompt(candidates: list[BreakingCandidateItem]) -> str:
    lines = ["Updates to judge:"]
    for index, candidate in enumerate(candidates, start=1):
        lines.append(f"B{index}: {_name(candidate)}")
        if candidate.story_title:
            lines.append(f"  Story: {candidate.story_title}")
        if candidate.earlier_headlines:
            lines.append(
                "  Earlier in this story: " + "; ".join(candidate.earlier_headlines)
            )
        else:
            lines.append("  New story: no earlier updates.")
        lines.extend(
            f"  - {title}" for title in candidate.article_titles[:TITLES_PER_UPDATE]
        )
    return "\n".join(lines)


def read_breaking_verdicts(
    candidates: list[BreakingCandidateItem], decision: BreakingDecision
) -> dict[str, bool]:
    labels = {f"B{i}": c.id for i, c in enumerate(candidates, start=1)}
    verdicts = {candidate.id: False for candidate in candidates}
    answered: set[str] = set()
    for verdict in decision.verdicts:
        label = verdict.update.strip()
        if label not in labels or label in answered:
            continue
        answered.add(label)
        verdicts[labels[label]] = verdict.breaking
    return verdicts
