"""SQL expressions for the personalized news-entry score and its affinity part.

    explicit_affinity = tag_weight + region_weight + entity_weight
    affinity          = explicit_affinity + entity_signal_weight
    score             = affinity
                      + saved_story_weight
                      + breaking_weight
                      + RECENCY_WEIGHT * (0.5 ** (hours_old / HALF_LIFE_HOURS))

`build_affinity_expression` returns `affinity`: how well an entry matches the
user, with no recency term, for rankings that must not favour fresh entries
(Top stories). `build_news_score_expression` returns `score`, which the feed
ranks by. `build_explicit_affinity_expression` returns `explicit_affinity`,
only what the reader set themselves.

- `tag_weight`: `1.0` when the user's stored preference for the entry's tag
  is `priority` (`infrastructure.models.user.TagPreference`, via the
  `selected_tags` table), `0.0` for `normal` or an absent row. `muted` never
  reaches this expression -- the feed query (`crud/feed.py`) already filters those
  entries out before this ever runs.
- `region_weight`: computed from every region the entry is tagged with
  (`infrastructure.models.news.news_entry_regions`, via `role`). For each
  tagged region `r`:
    - `role_w[r]`: `subject=1.0`, `involved=0.5`, `mentioned=0.0`, from
      *this entry's* role for `r`.
    - `prior(r)`: this user's own `selected_regions` row for `r` --
      `fewer=-0.5`, `priority=+1.0`, no row -> `0.0`. Nothing is inherited
      (KER-149): a preference on the EU applies only to entries tagged
      "EU", never to an entry tagged only with a member country, and a
      country's area (`parent_id`) plays no part.
    - `w[r]`: an area (`RegionKind.AREA`) is hardcoded `0.0` -- areas only
      group countries for display (none are created after KER-149). Every
      other region's `w[r]` is `prior(r)`.
    - `region_weight = clamp(pos + neg, -1, 1)`, where
      `pos = max(role_w[r] * max(w[r], 0))` and
      `neg = min(role_w[r] * min(w[r], 0))`, taken over the entry's own
      tagged regions -- the strongest boost and the strongest demotion,
      taken *separately* rather than averaged, then combined and
      clamped. `0.0` (not `NULL`) when the entry has no regions at all,
      via `coalesce` -- unlike `tag_weight`, an entry with zero regions
      must not poison the rest of the `+` sum, since most entries won't
      carry any until KER-139 ships.
- `entity_weight`: from the reader's `user_entity_preferences` rows
  (`infrastructure.models.user.UserEntityPreference`) for the entities on
  the entry (`news_entry_entities`). Each matching entity adds `follow=+1.0`
  or `less=-0.5`; the sum is clamped to `[-1, 1]` and is `0.0` via
  `coalesce` when no entity on the entry has a rule. `mute` adds `0.0`:
  stories with a muted entity are dropped before scoring, by
  `build_ranked_feed_query` (api/domains/ranking/crud/feed.py) for the feed and by
  `build_top_story_candidates` (api/domains/ranking/service/top_stories.py) for Top
  stories.
- `entity_signal_weight` (KER-197): the sum of the reader's learned
  `user_entity_signals` weights (`infrastructure.models.user.
  UserEntitySignal`) for the entities on the entry, capped at
  `_ENTITY_SIGNAL_CAP = 0.3` so an explicit follow (+1) always outweighs
  it. `0.0` via `coalesce` when no entity on the entry has a signal. An
  entity the reader set to `mute` or `less` contributes nothing, whatever
  its stored weight, so a rule change takes effect without waiting for
  the daily `learn-entity-signals` job. How weights are learned lives in
  `api/domains/engagement/rules.py`.
- `saved_story_weight` (KER-242): `SAVED_STORY_WEIGHT = 1.0`, as much as
  following one entity, when the entry's story update belongs to a story
  the reader saved (`infrastructure.models.user.StoryBookmark`), else
  `0.0`. Every article of a saved story gets it, including ones from
  before it was saved, so a story update (scored as its articles'
  average) is boosted as a whole; recency still decays it. It is in
  `score` only, not `affinity`: Top stories ranks by affinity and adds the
  same weight itself (KER-243). Saving a story doesn't rebuild the feed;
  the boost applies from the next rebuild (every ingest run).
- `breaking_weight` (KER-263): `BREAKING_WEIGHT = 2.0` when the entry's
  story update is actively breaking (judged breaking by
  `flag-breaking-updates` and its first article under 24 hours old, see
  `api.domains.stories.service.breaking.actively_breaking_condition`) and
  the reader has `users.include_breaking_news` on, else `0.0`. Twice a
  Follow and as much as a brand-new article's recency, so a disaster in a
  region set to Fewer (at most -1) still rises near the top while it's
  fresh. In `score` only, not `affinity`: Top stories adds the same weight
  itself (KER-264). "Now" is when the feed is rebuilt, so the boost lapses
  at the first rebuild after the 24 hours (ingest runs every 30 minutes).
- `hours_old`: `(now() - NewsEntryModel.date) / 1 hour`. Exponential decay:
  `RECENCY_WEIGHT` at `hours_old` = 0, half that every `HALF_LIFE_HOURS`.
- The decay exponent (`hours_old / HALF_LIFE_HOURS`) is clamped to
  `[-_MAX_DECAY_EXPONENT, _MAX_DECAY_EXPONENT]` before reaching `POWER`.
  Postgres's `float8` `POWER` raises `NumericValueOutOfRange` ("underflow")
  for a result too small to represent as a *normal* double rather than
  silently returning 0.0 the way Python does -- which happens for any
  `hours_old` past ~12,264 (~1.4 years), i.e. any article older than that
  would otherwise crash every scored query it appears in. `_MAX_DECAY_
  EXPONENT = 1000.0` keeps `POWER`'s result (~1e-301 at the cap) safely
  inside `float8`'s normal range while remaining just as functionally zero
  for ranking purposes. The clamp is symmetric so a corrupt future-dated
  `date` (a negative `hours_old`, driving `POWER` the other way) can't
  trigger the mirror-image overflow error either.

`build_explicit_affinity_expression`, `build_affinity_expression` and
`build_news_score_expression` each return a *correlated* scalar SQL expression:
each inner subquery has a `WHERE ... = NewsEntryModel.id` correlated to
whichever `NewsEntryModel` row the enclosing query is iterating over. That
makes it a drop-in for `.order_by(...)` on a query that already selects from
`NewsEntryModel` -- it is not a standalone filter and does not belong in a
bare `.where(...)`.

`select_positive_region_ids` lists the regions that currently push a user's
affinity up (`w[r] > 0`). Top stories uses it to show *why* a story matched
(api.domains.ranking.crud.story_scores.select_entry_match_facts).
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Float, and_, case, cast, extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from api.domains.stories.service.breaking import actively_breaking_condition
from infrastructure.models.news import (
    NewsEntryModel,
    Region,
    RegionKind,
    RegionRole,
    StoryUpdate,
    news_entry_entities,
    news_entry_regions,
    news_entry_tags,
)
from infrastructure.models.user import (
    EntityRule,
    RegionPreference,
    StoryBookmark,
    TagPreference,
    User,
    UserEntityPreference,
    UserEntitySignal,
    selected_regions,
    selected_tags,
)

SAVED_STORY_WEIGHT = 1.0
"""What saving a story adds to the score of its articles (KER-242) and to
the story's Top stories rank (KER-243): as much as following one entity."""

BREAKING_WEIGHT = 2.0
"""What an actively breaking update adds to its articles' score (KER-263)
and to its story's Top stories rank (KER-264), for readers with Include
breaking news on."""

_RECENCY_WEIGHT = 2.0
_HALF_LIFE_HOURS = 12.0
_MAX_DECAY_EXPONENT = 1000.0


def _role_weight(role_column):
    """subject -> 1.0, involved -> 0.5, mentioned (or anything else) -> 0.0:
    how much a region's preference counts on an entry."""
    return case(
        (role_column == RegionRole.SUBJECT, 1.0),
        (role_column == RegionRole.INVOLVED, 0.5),
        else_=0.0,
    )


def _build_region_weight_expression(user_id: uuid.UUID) -> ColumnElement:
    """The `region_weight` term -- see module docstring for the formula.
    Correlated to whichever `NewsEntryModel` row the enclosing query is
    iterating over, same convention as `build_news_score_expression`'s
    other terms."""
    ner_this = news_entry_regions.alias("ner_score_this")
    region_self = Region.__table__.alias("region_score_self")
    pref_self = selected_regions.alias("pref_score_self")

    region_specific_weight = case(
        (region_self.c.kind == RegionKind.AREA, cast(0.0, Float)),
        (pref_self.c.preference == RegionPreference.PRIORITY, cast(1.0, Float)),
        (pref_self.c.preference == RegionPreference.FEWER, cast(-0.5, Float)),
        else_=cast(0.0, Float),
    )
    this_role_weight = _role_weight(ner_this.c.role)

    per_region = (
        select(
            (
                this_role_weight
                * func.greatest(region_specific_weight, cast(0.0, Float))
            ).label("pos_term"),
            (
                this_role_weight * func.least(region_specific_weight, cast(0.0, Float))
            ).label("neg_term"),
        )
        .select_from(ner_this)
        .join(region_self, region_self.c.id == ner_this.c.region_id)
        .outerjoin(
            pref_self,
            (pref_self.c.region_id == region_self.c.id)
            & (pref_self.c.user_id == user_id),
        )
        .where(ner_this.c.news_entry_id == NewsEntryModel.id)
        .correlate(NewsEntryModel)
        .subquery("per_region_score")
    )

    pos = (
        select(func.max(per_region.c.pos_term))
        .select_from(per_region)
        .correlate(NewsEntryModel)
        .scalar_subquery()
    )
    neg = (
        select(func.min(per_region.c.neg_term))
        .select_from(per_region)
        .correlate(NewsEntryModel)
        .scalar_subquery()
    )

    return func.greatest(
        cast(-1.0, Float),
        func.least(
            cast(1.0, Float),
            func.coalesce(pos, cast(0.0, Float)) + func.coalesce(neg, cast(0.0, Float)),
        ),
    )


def _build_tag_weight_expression(user_id: uuid.UUID) -> ColumnElement:
    """The `tag_weight` term: `1.0` for a `priority` tag, else `0.0`. See
    the module docstring."""
    return (
        select(
            case(
                (selected_tags.c.preference == TagPreference.PRIORITY, 1.0),
                else_=0.0,
            )
        )
        .select_from(news_entry_tags)
        .outerjoin(
            selected_tags,
            (selected_tags.c.tag_id == news_entry_tags.c.tag_id)
            & (selected_tags.c.user_id == user_id),
        )
        .where(news_entry_tags.c.news_entry_id == NewsEntryModel.id)
        .correlate(NewsEntryModel)
        .scalar_subquery()
    )


def _build_recency_expression() -> ColumnElement:
    """The recency term, `RECENCY_WEIGHT * 0.5 ** (hours_old / HALF_LIFE)`,
    with the decay exponent clamped. Not personalised. See the module
    docstring."""
    hours_old = extract("epoch", func.now() - NewsEntryModel.date) / 3600.0
    decay_exponent = func.greatest(
        cast(-_MAX_DECAY_EXPONENT, Float),
        func.least(cast(_MAX_DECAY_EXPONENT, Float), hours_old / _HALF_LIFE_HOURS),
    )
    return cast(_RECENCY_WEIGHT, Float) * func.power(cast(0.5, Float), decay_exponent)


_ENTITY_FOLLOW_WEIGHT = 1.0
_ENTITY_LESS_WEIGHT = -0.5


def _build_entity_weight_expression(user_id: uuid.UUID) -> ColumnElement:
    """The `entity_weight` term: the sum over the entry's entities of
    `follow` +1 and `less` -0.5, clamped to [-1, 1]. `0.0` when no entity
    on the entry has a rule. See the module docstring."""
    per_entity = case(
        (UserEntityPreference.rule == EntityRule.FOLLOW, _ENTITY_FOLLOW_WEIGHT),
        (UserEntityPreference.rule == EntityRule.LESS, _ENTITY_LESS_WEIGHT),
        else_=0.0,
    )
    total = (
        select(func.sum(cast(per_entity, Float)))
        .select_from(news_entry_entities)
        .join(
            UserEntityPreference,
            (UserEntityPreference.entity_id == news_entry_entities.c.entity_id)
            & (UserEntityPreference.user_id == user_id),
        )
        .where(news_entry_entities.c.news_entry_id == NewsEntryModel.id)
        .correlate(NewsEntryModel)
        .scalar_subquery()
    )
    return func.greatest(
        cast(-1.0, Float),
        func.least(cast(1.0, Float), func.coalesce(total, cast(0.0, Float))),
    )


_ENTITY_SIGNAL_CAP = 0.3


def _build_entity_signal_expression(user_id: uuid.UUID) -> ColumnElement:
    """The `entity_signal_weight` term: the reader's learned signal weights
    for the entry's entities, skipping muted and `less` entities, summed and
    capped at `_ENTITY_SIGNAL_CAP`. See the module docstring."""
    ruled_out = select(UserEntityPreference.entity_id).where(
        UserEntityPreference.user_id == user_id,
        UserEntityPreference.rule.in_([EntityRule.MUTE, EntityRule.LESS]),
    )
    total = (
        select(func.sum(UserEntitySignal.weight))
        .select_from(news_entry_entities)
        .join(
            UserEntitySignal,
            (UserEntitySignal.entity_id == news_entry_entities.c.entity_id)
            & (UserEntitySignal.user_id == user_id),
        )
        .where(
            news_entry_entities.c.news_entry_id == NewsEntryModel.id,
            UserEntitySignal.entity_id.not_in(ruled_out),
        )
        .correlate(NewsEntryModel)
        .scalar_subquery()
    )
    return func.least(
        cast(_ENTITY_SIGNAL_CAP, Float), func.coalesce(total, cast(0.0, Float))
    )


def build_explicit_affinity_expression(user_id: uuid.UUID) -> ColumnElement:
    """The part of the affinity the reader set themselves:
    `tag_weight + region_weight + entity_weight`, without the learned
    `entity_signal_weight`. See the module docstring."""
    return (
        _build_tag_weight_expression(user_id)
        + _build_region_weight_expression(user_id)
        + _build_entity_weight_expression(user_id)
    )


def build_affinity_expression(user_id: uuid.UUID) -> ColumnElement:
    """How well an entry matches `user_id`, with no recency term:
    `explicit_affinity + entity_signal_weight`. Use it for rankings that must
    not favour fresh entries (Top stories). See the module docstring for
    each term."""
    return build_explicit_affinity_expression(
        user_id
    ) + _build_entity_signal_expression(user_id)


def _build_saved_story_expression(user_id: uuid.UUID) -> ColumnElement:
    """The `saved_story_weight` term: `SAVED_STORY_WEIGHT` when the entry's
    story update belongs to a story `user_id` saved, else `0.0`. See the
    module docstring."""
    saved = (
        select(StoryBookmark.id)
        .join(StoryUpdate, StoryUpdate.story_id == StoryBookmark.story_id)
        .where(
            StoryUpdate.id == NewsEntryModel.story_update_id,
            StoryBookmark.user_id == user_id,
        )
        .correlate(NewsEntryModel)
        .exists()
    )
    return case((saved, cast(SAVED_STORY_WEIGHT, Float)), else_=cast(0.0, Float))


def _build_breaking_expression(user_id: uuid.UUID, now: datetime) -> ColumnElement:
    """The `breaking_weight` term: `BREAKING_WEIGHT` when the entry's story
    update is actively breaking at `now` and `user_id` includes breaking
    news, else `0.0`. See the module docstring."""
    breaking = (
        select(StoryUpdate.id)
        .where(
            StoryUpdate.id == NewsEntryModel.story_update_id,
            actively_breaking_condition(now),
        )
        .correlate(NewsEntryModel)
        .exists()
    )
    opted_in = (
        select(User.id)
        .where(User.id == user_id, User.include_breaking_news.is_(True))
        .exists()
    )
    return case(
        (and_(breaking, opted_in), cast(BREAKING_WEIGHT, Float)),
        else_=cast(0.0, Float),
    )


def build_news_score_expression(user_id: uuid.UUID) -> ColumnElement:
    """The feed's score: `build_affinity_expression(user_id)` plus the
    saved-story boost, the breaking boost and recency. See the module
    docstring for the formula. `user_id` is whose preferences, saved stories
    and breaking-news setting the score is personalized against."""
    return (
        build_affinity_expression(user_id)
        + _build_saved_story_expression(user_id)
        + _build_breaking_expression(user_id, datetime.now(UTC))
        + _build_recency_expression()
    )


async def select_positive_region_ids(user_id: uuid.UUID, db: AsyncSession) -> set[str]:
    """Regions whose weight `w[r]` (see the module docstring) is positive
    for `user_id`: the non-area regions they set to priority. Used to
    explain a story's affinity ("matched")."""
    stmt = (
        select(Region.id)
        .join(
            selected_regions,
            (selected_regions.c.region_id == Region.id)
            & (selected_regions.c.user_id == user_id),
        )
        .where(
            Region.kind != RegionKind.AREA,
            selected_regions.c.preference == RegionPreference.PRIORITY,
        )
    )
    result = await db.execute(stmt)
    return {row[0] for row in result.all()}
