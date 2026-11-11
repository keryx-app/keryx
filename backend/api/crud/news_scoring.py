"""SQL expressions for the personalized news-entry score and its affinity part.

    affinity = tag_weight
             + region_weight
             + clamp(sum(entity_weights), -1, 1)
    score    = affinity
             + RECENCY_WEIGHT * (0.5 ** (hours_old / HALF_LIFE_HOURS))

`build_affinity_expression` returns `affinity`: how well an entry matches the
user, with no recency term, for rankings that must not favour fresh entries
(the Briefing). `build_news_score_expression` returns `score`, which the feed
ranks by.

- `tag_weight`: `1.0` when the user's stored preference for the entry's tag
  is `priority` (`infrastructure.models.user.TagPreference`, via the
  `selected_tags` table), `0.0` for `normal` or an absent row. `muted` never
  reaches this expression -- `select_news_entries_excluding_tags` (api/crud/
  news.py) already filters those entries out before this ever runs.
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
      group countries for display, so an area tag (none are created after
      KER-149) never enters the shrinkage below, regardless of votes. Every
      other region's `w[r]` is `prior(r)` shrunk toward this user's
      voting history on *other* entries carrying region `r` (the same
      `Vote` table `entity_weight` already uses, joined via
      `news_entry_regions` instead of `news_entry_entities`), with each
      contributing vote weighted by *that other entry's* `role_w` for
      `r` -- a vote on an entry where `r` was only `mentioned`
      contributes nothing:
      `w[r] = (weighted_vote_sum[r] + k * prior(r)) / (effective_n[r] + k)`,
      `k = _SHRINKAGE_K = 5.0`.
    - `region_weight = clamp(pos + neg, -1, 1)`, where
      `pos = max(role_w[r] * max(w[r], 0))` and
      `neg = min(role_w[r] * min(w[r], 0))`, taken over the entry's own
      tagged regions -- the strongest boost and the strongest demotion,
      taken *separately* rather than averaged, then combined and
      clamped. `0.0` (not `NULL`) when the entry has no regions at all,
      via `coalesce` -- unlike `tag_weight`, an entry with zero regions
      must not poison the rest of the `+` sum, since most entries won't
      carry any until KER-139 ships.
- `entity_weights`, summed: for every entity linked to the entry, the user's
  net vote count (+1 per upvote, -1 per downvote) across every article --
  including this one -- that carries that same entity. Two matching entities
  each contribute their own net count, so an entry mentioning two of a
  user's favourites scores higher before the clamp -- deliberate, per the
  "Formula 1" + "Verstappen" rationale in the feature's plan.
- `clamp(..., -1, 1)`: keeps a headline stuffed with favourite entities from
  drowning out `tag_weight` or permanently beating a fresher article. Wraps
  the *sum*, not each entity's individual contribution. (`region_weight` has
  its own separate clamp, described above -- the two never share one.)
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

Both `build_affinity_expression` and `build_news_score_expression` return a
*correlated* scalar SQL expression:
each inner subquery has a `WHERE ... = NewsEntryModel.id` correlated to
whichever `NewsEntryModel` row the enclosing query is iterating over. That
makes it a drop-in for `.order_by(...)` on a query that already selects from
`NewsEntryModel` -- it is not a standalone filter and does not belong in a
bare `.where(...)`.

`select_positive_region_ids` and `select_positive_entity_ids` list the
regions and entities that currently push a user's affinity up (`w[r] > 0`,
and a positive net vote count). The Briefing uses them to show *why* an item
matched (api.services.briefing_pool).
"""

import uuid

from sqlalchemy import Float, case, cast, extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from infrastructure.models.news import (
    NewsEntryModel,
    Region,
    RegionKind,
    RegionRole,
    news_entry_entities,
    news_entry_regions,
    news_entry_tags,
)
from infrastructure.models.user import (
    RegionPreference,
    TagPreference,
    Vote,
    VoteType,
    selected_regions,
    selected_tags,
)

_RECENCY_WEIGHT = 2.0
_HALF_LIFE_HOURS = 12.0
_MAX_DECAY_EXPONENT = 1000.0
_SHRINKAGE_K = 5.0


def _role_weight(role_column):
    """`subject` -> 1.0, `involved` -> 0.5, `mentioned` (or anything else)
    -> 0.0. Shared between a region's role on the entry being scored and a
    region's role on whichever *other* entry a vote being credited toward
    that region was cast on."""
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

    prior = case(
        (pref_self.c.preference == RegionPreference.PRIORITY, 1.0),
        (pref_self.c.preference == RegionPreference.FEWER, -0.5),
        else_=0.0,
    )

    ner_other = news_entry_regions.alias("ner_score_other")
    vote_sign = case(
        (Vote.vote_type == VoteType.UPVOTE, 1.0),
        (Vote.vote_type == VoteType.DOWNVOTE, -1.0),
        else_=0.0,
    )
    other_role_weight = _role_weight(ner_other.c.role)
    weighted_vote_sum = (
        select(func.coalesce(func.sum(vote_sign * other_role_weight), 0.0))
        .select_from(ner_other)
        .join(
            Vote,
            (Vote.news_entry_id == ner_other.c.news_entry_id)
            & (Vote.user_id == user_id),
        )
        .where(ner_other.c.region_id == ner_this.c.region_id)
        .correlate(ner_this)
        .scalar_subquery()
    )
    effective_n = (
        select(func.coalesce(func.sum(other_role_weight), 0.0))
        .select_from(ner_other)
        .join(
            Vote,
            (Vote.news_entry_id == ner_other.c.news_entry_id)
            & (Vote.user_id == user_id),
        )
        .where(ner_other.c.region_id == ner_this.c.region_id)
        .correlate(ner_this)
        .scalar_subquery()
    )

    region_specific_weight = case(
        (region_self.c.kind == RegionKind.AREA, cast(0.0, Float)),
        else_=(weighted_vote_sum + cast(_SHRINKAGE_K, Float) * prior)
        / (effective_n + cast(_SHRINKAGE_K, Float)),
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


def _build_entity_weight_expression(user_id: uuid.UUID) -> ColumnElement:
    """The `clamp(sum(entity_weights), -1, 1)` term. See the module
    docstring."""
    nee_this = news_entry_entities.alias("nee_score_this")
    nee_other = news_entry_entities.alias("nee_score_other")
    vote_sign = case(
        (Vote.vote_type == VoteType.UPVOTE, 1.0),
        (Vote.vote_type == VoteType.DOWNVOTE, -1.0),
        else_=0.0,
    )
    entity_weight_sum = (
        select(func.coalesce(func.sum(vote_sign), 0.0))
        .select_from(nee_this)
        .join(nee_other, nee_other.c.entity_id == nee_this.c.entity_id)
        .join(
            Vote,
            (Vote.news_entry_id == nee_other.c.news_entry_id)
            & (Vote.user_id == user_id),
        )
        .where(nee_this.c.news_entry_id == NewsEntryModel.id)
        .correlate(NewsEntryModel)
        .scalar_subquery()
    )
    return func.greatest(
        cast(-1.0, Float), func.least(cast(1.0, Float), entity_weight_sum)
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


def build_affinity_expression(user_id: uuid.UUID) -> ColumnElement:
    """How well an entry matches `user_id`, with no recency term:
    `tag_weight + region_weight + clamp(sum(entity_weights), -1, 1)`. Use it
    for rankings that must not favour fresh entries (the Briefing). See the
    module docstring for each term."""
    return (
        _build_tag_weight_expression(user_id)
        + _build_region_weight_expression(user_id)
        + _build_entity_weight_expression(user_id)
    )


def build_news_score_expression(user_id: uuid.UUID) -> ColumnElement:
    """The feed's score: `build_affinity_expression(user_id)` plus recency.
    See the module docstring for the formula. `user_id` is whose tag/region
    preferences and vote history the score is personalized against."""
    return build_affinity_expression(user_id) + _build_recency_expression()


def _vote_sign():
    return case(
        (Vote.vote_type == VoteType.UPVOTE, 1.0),
        (Vote.vote_type == VoteType.DOWNVOTE, -1.0),
        else_=0.0,
    )


async def select_positive_region_ids(user_id: uuid.UUID, db: AsyncSession) -> set[str]:
    """Regions whose personal weight `w[r]` (see the module docstring) is
    positive for `user_id`. `w[r]`'s denominator is always positive, so
    `w[r] > 0` exactly when `weighted_vote_sum[r] + k * prior(r) > 0`. Areas
    are always 0. Used to explain a briefing item's affinity ("matched")."""
    weighted_votes = (
        select(
            news_entry_regions.c.region_id.label("region_id"),
            func.sum(_vote_sign() * _role_weight(news_entry_regions.c.role)).label(
                "weighted"
            ),
        )
        .select_from(news_entry_regions)
        .join(
            Vote,
            (Vote.news_entry_id == news_entry_regions.c.news_entry_id)
            & (Vote.user_id == user_id),
        )
        .group_by(news_entry_regions.c.region_id)
        .subquery("weighted_region_votes")
    )
    prior = case(
        (selected_regions.c.preference == RegionPreference.PRIORITY, 1.0),
        (selected_regions.c.preference == RegionPreference.FEWER, -0.5),
        else_=0.0,
    )
    stmt = (
        select(Region.id)
        .select_from(Region)
        .outerjoin(weighted_votes, weighted_votes.c.region_id == Region.id)
        .outerjoin(
            selected_regions,
            (selected_regions.c.region_id == Region.id)
            & (selected_regions.c.user_id == user_id),
        )
        .where(
            Region.kind != RegionKind.AREA,
            func.coalesce(weighted_votes.c.weighted, 0.0)
            + cast(_SHRINKAGE_K, Float) * prior
            > 0,
        )
    )
    result = await db.execute(stmt)
    return {row[0] for row in result.all()}


async def select_positive_entity_ids(user_id: uuid.UUID, db: AsyncSession) -> set[str]:
    """Entities with a positive net vote count for `user_id` across every
    article carrying them -- the entities that add to `entity_weights`. Used
    to explain a briefing item's affinity ("matched")."""
    stmt = (
        select(news_entry_entities.c.entity_id)
        .join(
            Vote,
            (Vote.news_entry_id == news_entry_entities.c.news_entry_id)
            & (Vote.user_id == user_id),
        )
        .group_by(news_entry_entities.c.entity_id)
        .having(func.sum(_vote_sign()) > 0)
    )
    result = await db.execute(stmt)
    return {row[0] for row in result.all()}
