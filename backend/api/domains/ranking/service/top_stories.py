"""Top stories: a reader's ranked stories for the past day, week or month.

Candidates (KER-215): once per ingest run, `compute_top_story_candidates`
builds one candidate set per period and stores it in `top_story_candidates`,
shared by every reader. It loads the Month window's entries once
(`select_story_entries`), takes Day and Week as the stories with an entry in
their own window (`split_entries_by_period`), and merges each story's updates
in each set into one candidate with `build_story_candidates`, off the event
loop. The importance
reference comes from `api.domains.ranking.service.candidates`.

Per request (`get_top_stories`, KER-204), only the per-reader work runs:

1. The period's stored set, grouped by candidate (`group_candidates`).
2. Each candidate's affinity: its best article's (`best_entries`). A
   candidate with an article carrying an entity the reader muted is
   dropped.
3. `rank_top_stories` (KER-202, rules below).
4. The winners' articles, regions, texts and `Matched` facts are loaded and
   assembled into `TopStoryItem`s (`assemble_top_story_items`). `Matched`
   is loaded after ranking because ranking doesn't use it, and the window
   can hold far more candidates than are shown.

The window ends when the set was computed. Before the first computation the
result is empty.

Unpersonalized (KER-235, `personalized=False`): step 2 is skipped, so every
candidate's affinity is 0 and importance alone decides, as for a reader with
no preferences, and `matched` is empty. Muted topics and entities still drop
stories: a mute means "never show me this".

Ranking (KER-202) is a pure function over plain data. No I/O, and no LLM
picks or orders stories. The rules:

- Week and month keep only candidates covered by MIN_PUBLISHERS (2) or more
  publishers. Day keeps everything.
- A candidate carrying any topic the reader has muted is dropped.
- score = affinity + W_IMPORTANCE * importance
  (api.domains.ranking.service.scoring), plus SAVED_STORY_WEIGHT
  (api.domains.ranking.crud.scoring, the same boost All news gives) when the reader
  saved the story (KER-243). A reader with no preferences has affinity 0
  everywhere, so importance alone decides. Unpersonalized, the saved boost
  is skipped as affinity is. The rules above still drop a saved story.
- plus BREAKING_WEIGHT (the same +2.0 All news gives, KER-264) when one of
  the candidate's updates in the period is breaking and under 24 hours old
  at request time (`api.domains.stories.service.breaking`), for a reader
  with Include breaking news on. The stored sets are shared and computed
  per ingest, so the window is checked per request. Unpersonalized, the
  breaking boost is skipped like the saved one, but the item still says
  it's breaking. The rules above still drop a breaking story.
- Highest score first. Ties go to the newest article, then to
  `candidate_id`, so the order is stable.
- The top PERIOD_LIMITS[period] are returned, each with a 1-based `rank`.

A candidate is a whole story (KER-225): the stored set already merges each
story's updates with articles in the period into one candidate
(`build_story_candidates`), so the rules above rank stories by what
happened to them inside the period. Each item then shows:

- `title`: the story's title, else the representative update's headline,
  else its article's title.
- `period_updates`: the candidate's updates, oldest first, each with its
  headline (else its newest article's title), its summary when one has been
  written, the date of its first article inside the window, and its distinct
  publishers inside the window.
- `earlier_updates`: up to MAX_EARLIER_UPDATES of the story's updates that
  started before the window, newest first, and `update_count`, every update
  of the story. These feed the "part of a bigger story" marker.
- `bookmarked`: whether the reader saved the story (KER-241), read live.
- `is_breaking`: whether the breaking boost's condition holds for it
  (KER-264), whether or not the ranking was personalized.
"""

import asyncio
import logging
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.ranking.crud.candidates import (
    replace_top_story_candidates,
    select_story_entries,
    select_story_publisher_counts,
    select_story_timelines,
    select_top_candidates_computed_at,
    select_top_story_candidates,
)
from api.domains.ranking.crud.story_scores import (
    select_entry_match_facts,
    select_item_ids_with_entities,
    select_top_candidate_entry_affinities,
)
from api.domains.ranking.rules.top_stories import (
    PERIOD_WINDOWS,
    RankedStory,
    _build_period_candidates,
    assemble_top_story_items,
    breaking_candidate_ids,
    build_top_story_candidates,
    rank_top_stories,
)
from api.domains.ranking.service.candidates import (
    IMPORTANCE_WINDOW_DAYS,
    compute_importance_reference,
)
from api.domains.ranking.service.scoring import (
    CandidateGroup,
    best_entries,
    group_candidates,
)
from api.domains.ranking.types import EntryAffinityRow, Period, TopStories
from api.domains.stories.service.bookmarks import bookmarked_story_ids
from api.domains.stories.service.breaking import actively_breaking_update_ids
from api.domains.stories.service.texts import story_texts
from api.domains.stories.service.view import story_articles, subject_regions
from api.domains.users.service.entity_preferences import muted_entity_ids
from api.domains.users.service.feed_settings import get_feed_settings
from api.domains.users.service.users import muted_tag_ids

logger = logging.getLogger(__name__)


"""Week and month drop stories with fewer publishers than this."""


async def compute_top_story_candidates(now: datetime, db: AsyncSession) -> int:
    """Recomputes every period's set in `top_story_candidates` as of `now`.
    Returns the number of rows written."""
    reference = compute_importance_reference(
        await select_story_publisher_counts(
            now - timedelta(days=IMPORTANCE_WINDOW_DAYS), db
        )
    )
    entries = await select_story_entries(now - max(PERIOD_WINDOWS.values()), db)
    # CPU-bound (numpy over every active story): keep it off the event loop.
    sets = await asyncio.to_thread(_build_period_candidates, entries, now, reference)
    await replace_top_story_candidates(sets, now, db)
    return sum(len(rows) for rows in sets.values())


@dataclass(frozen=True)
class _Mutes:
    item_ids: set[str]
    tag_ids: set[str]


async def _load_mutes(user_id: uuid.UUID, db: AsyncSession) -> _Mutes:
    return _Mutes(
        item_ids=await select_item_ids_with_entities(
            await muted_entity_ids(user_id, db), db
        ),
        tag_ids=set(await muted_tag_ids(user_id, db)),
    )


async def _breaking_update_ids(
    groups: dict[str, CandidateGroup], now: datetime, db: AsyncSession
) -> set[str]:
    """The updates across `groups` that are breaking and under 24 hours old
    at `now`. The same for every reader."""
    item_ids = sorted({i for g in groups.values() for i in g.item_ids})
    return await actively_breaking_update_ids(item_ids, now, db)


async def _includes_breaking_news(user_id: uuid.UUID, db: AsyncSession) -> bool:
    return (await get_feed_settings(user_id, db)).include_breaking_news


async def _rank_for_reader(
    user_id: uuid.UUID,
    period: Period,
    groups: dict[str, CandidateGroup],
    mutes: _Mutes,
    personalized: bool,
    breaking_update_ids: set[str],
    db: AsyncSession,
) -> tuple[dict[str, EntryAffinityRow], list[RankedStory]]:
    """Steps 2 and 3 of the module docstring: each candidate's best article,
    the reader's saved stories and the breaking boost (none of them when
    unpersonalized), then the ranking. `breaking_update_ids` is empty for a
    reader who doesn't include breaking news."""
    best: dict[str, EntryAffinityRow] = {}
    saved: set[str] = set()
    breaking: set[str] = set()
    if personalized:
        breaking = breaking_candidate_ids(groups, breaking_update_ids)
        best = best_entries(
            groups,
            await select_top_candidate_entry_affinities(period.value, user_id, db),
        )
        saved = await bookmarked_story_ids(
            user_id, sorted({g.story_key for g in groups.values()}), db
        )
    ranked = rank_top_stories(
        build_top_story_candidates(groups, best, mutes.item_ids),
        period,
        muted_tag_ids=mutes.tag_ids,
        saved_story_ids=saved,
        breaking_candidate_ids=breaking,
    )
    return best, ranked


async def find_top_story_update_ids(
    user_ids: Sequence[uuid.UUID | str], db: AsyncSession
) -> list[str]:
    """Every update these readers' Top stories show right now: for each
    reader and period, personalized and not, the updates of each ranked
    story. Sorted. This is what story summaries are requested for (KER-236).
    Each period's stored set is loaded once and shared by every reader."""
    if not user_ids:
        return []
    now = datetime.now(UTC)
    groups_by_period = {
        period: group_candidates(await select_top_story_candidates(period.value, db))
        for period in Period
    }
    breaking_by_period = {
        period: await _breaking_update_ids(groups, now, db)
        for period, groups in groups_by_period.items()
        if groups
    }
    shown: set[str] = set()
    for user_id in (uuid.UUID(str(u)) for u in user_ids):
        mutes = await _load_mutes(user_id, db)
        includes_breaking = await _includes_breaking_news(user_id, db)
        for period, groups in groups_by_period.items():
            if not groups:
                continue
            breaking = breaking_by_period[period] if includes_breaking else set()
            for personalized in (True, False):
                _, ranked = await _rank_for_reader(
                    user_id, period, groups, mutes, personalized, breaking, db
                )
                for story in ranked:
                    shown.update(groups[story.candidate_id].item_ids)
    return sorted(shown)


async def get_top_stories(
    user_id: uuid.UUID,
    period: Period,
    db: AsyncSession,
    now: datetime | None = None,
    personalized: bool = True,
) -> TopStories:
    """The reader's top stories for `period`, from the set the last ingest
    run stored. See the module docstring. `now` is the window's end only
    when no set has been computed yet. Logs how long it took, by period."""
    started = time.perf_counter()
    try:
        return await _rank_top_stories(
            user_id, period, db, now or datetime.now(UTC), personalized
        )
    finally:
        logger.info(
            "Top stories computed (period=%s, personalized=%s) in %d ms",
            period.value,
            personalized,
            round((time.perf_counter() - started) * 1000),
        )


async def _rank_top_stories(
    user_id: uuid.UUID,
    period: Period,
    db: AsyncSession,
    now: datetime,
    personalized: bool,
) -> TopStories:
    window_end = await select_top_candidates_computed_at(db) or now
    window_start = window_end - PERIOD_WINDOWS[period]

    groups = group_candidates(await select_top_story_candidates(period.value, db))
    mutes = await _load_mutes(user_id, db)
    breaking_update_ids = (
        await _breaking_update_ids(groups, now, db)
        if groups and await _includes_breaking_news(user_id, db)
        else set()
    )
    best, ranked = await _rank_for_reader(
        user_id, period, groups, mutes, personalized, breaking_update_ids, db
    )

    winners = [story.candidate_id for story in ranked]
    item_ids = [item_id for cid in winners for item_id in groups[cid].item_ids]
    articles = await story_articles(item_ids, db)
    regions = await subject_regions([a.entry_id for a in articles], db)
    texts = await story_texts(item_ids, db)
    story_ids = sorted({groups[cid].story_key for cid in winners})
    timelines = await select_story_timelines(story_ids, db)
    saved = await bookmarked_story_ids(user_id, story_ids, db)
    best_entry_ids = [best[cid].entry_id for cid in winners if cid in best]
    matches = (
        await select_entry_match_facts(best_entry_ids, user_id, db)
        if best_entry_ids
        else {}
    )
    return TopStories(
        period=period,
        window_start=window_start,
        window_end=window_end,
        items=assemble_top_story_items(
            ranked,
            groups,
            best,
            matches,
            articles,
            regions,
            texts,
            window_start,
            timelines,
            saved,
            breaking_candidate_ids(groups, breaking_update_ids),
        ),
    )
