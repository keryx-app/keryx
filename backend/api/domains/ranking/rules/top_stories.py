"""Top stories as pure functions over plain data (no I/O): the period windows and
limits, ranking candidates (KER-202), building candidates from story entries,
splitting entries by period, and assembling the items readers see. The service
(`service/top_stories.py`) loads the data and calls these."""

from collections import Counter
from collections.abc import Sequence, Set
from dataclasses import dataclass
from datetime import datetime, timedelta

from api.domains.ranking.crud.scoring import BREAKING_WEIGHT, SAVED_STORY_WEIGHT
from api.domains.ranking.service.candidates import build_stories, build_story_candidates
from api.domains.ranking.service.scoring import (
    W_IMPORTANCE,
    CandidateGroup,
    CandidateScore,
    Matched,
)
from api.domains.ranking.types import (
    EntryAffinityRow,
    EntryMatchRow,
    Period,
    StoryCandidateRow,
    StoryEntryRow,
    StoryTimelineRow,
    TopStoryEarlierUpdate,
    TopStoryItem,
    TopStoryPeriodUpdate,
)
from api.domains.stories.service.view import (
    ArticleView,
    MatchedView,
    publisher_names,
    region_chips,
    representative_article,
    tag_chips,
)
from api.domains.stories.types import RegionChipRow, StoryArticleRow, StoryTextRow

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


@dataclass(frozen=True)
class TopStoryCandidate:
    """A story candidate scored for one reader. `score.tag_id` is the
    representative tag; `tag_ids` holds every tag across the merged stories,
    which the muted-topic rule checks."""

    score: CandidateScore
    tag_ids: frozenset[str]
    # The candidate's story, so a saved one can rank higher (KER-243).
    story_id: str | None = None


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
    saved_story_ids: Set[str] = frozenset(),
    breaking_candidate_ids: Set[str] = frozenset(),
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

    def score(c: TopStoryCandidate) -> float:
        saved = c.story_id is not None and c.story_id in saved_story_ids
        breaking = c.score.candidate_id in breaking_candidate_ids
        return (
            _combined(c.score)
            + (SAVED_STORY_WEIGHT if saved else 0.0)
            + (BREAKING_WEIGHT if breaking else 0.0)
        )

    kept = [c for c in candidates if _eligible(c, period, muted_tag_ids)]
    ordered = sorted(
        kept,
        key=lambda c: (
            -score(c),
            -c.score.latest_entry_at.timestamp(),
            c.score.candidate_id,
        ),
    )
    return [
        RankedStory(candidate=c, rank=position, score=score(c))
        for position, c in enumerate(ordered[: PERIOD_LIMITS[period]], start=1)
    ]


def breaking_candidate_ids(
    groups: dict[str, CandidateGroup], breaking_update_ids: Set[str]
) -> set[str]:
    """The candidates with at least one actively breaking update among
    their updates in the period (KER-264)."""
    if not breaking_update_ids:
        return set()
    return {
        candidate_id
        for candidate_id, group in groups.items()
        if breaking_update_ids.intersection(group.item_ids)
    }


MAX_ARTICLES = 10


MAX_EARLIER_UPDATES = 2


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
                story_id=group.story_key,
            )
        )
    return candidates


def _matched_view(facts: EntryMatchRow | None) -> MatchedView:
    if facts is None:
        return MatchedView(tags=[], regions=[], entities=[])
    return MatchedView(tags=facts.tags, regions=facts.regions, entities=facts.entities)


def period_updates(
    item_ids: Sequence[str],
    articles: list[StoryArticleRow],
    window_start: datetime,
    texts: dict[str, StoryTextRow],
    timeline: StoryTimelineRow | None,
) -> list[TopStoryPeriodUpdate]:
    """The candidate's updates with an article inside the window, oldest
    first. See the module docstring."""
    headlines = {u.id: u.headline for u in timeline.updates} if timeline else {}
    updates = []
    for item_id in item_ids:
        inside = [
            a for a in articles if a.item_id == item_id and a.date >= window_start
        ]
        if not inside:
            continue
        newest = max(inside, key=lambda a: (a.date, a.entry_id))
        text = texts.get(item_id)
        updates.append(
            TopStoryPeriodUpdate(
                id=item_id,
                headline=headlines.get(item_id) or newest.headline or newest.title,
                summary=text.summary if text else None,
                date=min(a.date for a in inside),
                publisher_count=len({a.source_id for a in inside}),
            )
        )
    return sorted(updates, key=lambda u: (u.date, u.id))


def earlier_updates(
    timeline: StoryTimelineRow | None,
    window_start: datetime,
    shown_ids: set[str],
) -> list[TopStoryEarlierUpdate]:
    """Up to MAX_EARLIER_UPDATES updates that started before the window and
    aren't among the period's, newest first."""
    if timeline is None:
        return []
    earlier = [
        u
        for u in timeline.updates
        if u.id not in shown_ids and u.first_entry_at < window_start
    ]
    return [
        TopStoryEarlierUpdate(id=u.id, headline=u.headline, date=u.first_entry_at)
        for u in reversed(earlier[-MAX_EARLIER_UPDATES:])
    ]


def assemble_top_story_items(
    ranked: list[RankedStory],
    groups: dict[str, CandidateGroup],
    best: dict[str, EntryAffinityRow],
    matches: dict[str, EntryMatchRow],
    articles: list[StoryArticleRow],
    subject_regions: dict[str, list[RegionChipRow]],
    texts: dict[str, StoryTextRow],
    window_start: datetime | None = None,
    timelines: dict[str, StoryTimelineRow] | None = None,
    saved_story_ids: set[str] | None = None,
    breaking_candidate_ids: Set[str] = frozenset(),
) -> list[TopStoryItem]:
    """Keeps the order of `ranked`. Tags, regions, publishers and the
    representative article follow api.domains.stories.service.view; title and the
    updates follow the module docstring. `headline` and `summary` come from
    the story's text when it has a headline, otherwise both are null. At most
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
        written = text if text is not None and text.summary is not None else None
        entry = best.get(story.candidate_id)
        timeline = (timelines or {}).get(group.story_key)
        start = window_start or group.earliest_entry_at
        in_period = period_updates(group.item_ids, own, start, texts, timeline)
        items.append(
            TopStoryItem(
                candidate_id=story.candidate_id,
                story_id=group.story_key,
                rank=story.rank,
                title=(timeline.title if timeline else None)
                or rep.headline
                or rep.title,
                tldr=timeline.tldr if timeline else None,
                headline=written.headline if written else None,
                summary=written.summary if written else None,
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
                    ArticleView(
                        entry_id=a.entry_id,
                        title=a.title,
                        url=a.url,
                        date=a.date,
                        publisher=a.source_name,
                        is_paywalled=a.is_paywalled,
                    )
                    for a in own[:MAX_ARTICLES]
                ],
                update_count=len(timeline.updates) if timeline else len(in_period),
                period_updates=in_period,
                earlier_updates=earlier_updates(
                    timeline, start, {u.id for u in in_period}
                ),
                bookmarked=group.story_key in (saved_story_ids or set()),
                is_breaking=story.candidate_id in breaking_candidate_ids,
            )
        )
    return items


def split_entries_by_period(
    entries: list[StoryEntryRow], now: datetime
) -> dict[Period, list[StoryEntryRow]]:
    """Each period's entries out of the longest window's: every entry of
    each story with an entry dated at or after the period's window start,
    `now - PERIOD_WINDOWS[period]`. The same rows `select_story_entries`
    would return for that window, given `entries` covers the longest one."""
    latest: dict[str, datetime] = {}
    for e in entries:
        if e.item_id not in latest or e.date > latest[e.item_id]:
            latest[e.item_id] = e.date
    return {
        period: [e for e in entries if latest[e.item_id] >= now - window]
        for period, window in PERIOD_WINDOWS.items()
    }


def _build_period_candidates(
    entries: list[StoryEntryRow], now: datetime, reference: float
) -> dict[str, list[StoryCandidateRow]]:
    return {
        period.value: build_story_candidates(build_stories(period_entries), reference)
        for period, period_entries in split_entries_by_period(entries, now).items()
    }
