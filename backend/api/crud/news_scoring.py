"""SQL expression for the personalized news-entry score.

    score = tag_weight
          + clamp(sum(entity_weights), -1, 1)
          + RECENCY_WEIGHT * (0.5 ** (hours_old / HALF_LIFE_HOURS))

- `tag_weight`: `1.0` when the user's stored preference for the entry's tag
  is `priority` (`infrastructure.models.user.TagPreference`, via the
  `selected_tags` table), `0.0` for `normal` or an absent row. `muted` never
  reaches this expression -- `select_news_entries_excluding_tags` (api/crud/
  news.py) already filters those entries out before this ever runs.
- `entity_weights`, summed: for every entity linked to the entry, the user's
  net vote count (+1 per upvote, -1 per downvote) across every article --
  including this one -- that carries that same entity. Two matching entities
  each contribute their own net count, so an entry mentioning two of a
  user's favourites scores higher before the clamp -- deliberate, per the
  "Formula 1" + "Verstappen" rationale in the feature's plan.
- `clamp(..., -1, 1)`: keeps a headline stuffed with favourite entities from
  drowning out `tag_weight` or permanently beating a fresher article. Wraps
  the *sum*, not each entity's individual contribution.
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

`build_news_score_expression` returns a *correlated* scalar SQL expression:
each inner subquery has a `WHERE ... = NewsEntryModel.id` correlated to
whichever `NewsEntryModel` row the enclosing query is iterating over. That
makes it a drop-in for `.order_by(...)` on a query that already selects from
`NewsEntryModel` -- it is not a standalone filter and does not belong in a
bare `.where(...)`.
"""

import uuid

from sqlalchemy import Float, case, cast, extract, func, select
from sqlalchemy.sql.elements import ColumnElement

from infrastructure.models.news import (
    NewsEntryModel,
    news_entry_entities,
    news_entry_tags,
)
from infrastructure.models.user import TagPreference, Vote, VoteType, selected_tags

_RECENCY_WEIGHT = 2.0
_HALF_LIFE_HOURS = 12.0
_MAX_DECAY_EXPONENT = 1000.0


def build_news_score_expression(user_id: uuid.UUID) -> ColumnElement:
    """See module docstring for the formula. `user_id` is whose tag
    preferences and vote history the score is personalized against."""
    tag_weight = (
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
    clamped_entity_weight = func.greatest(
        cast(-1.0, Float), func.least(cast(1.0, Float), entity_weight_sum)
    )

    hours_old = extract("epoch", func.now() - NewsEntryModel.date) / 3600.0
    decay_exponent = func.greatest(
        cast(-_MAX_DECAY_EXPONENT, Float),
        func.least(cast(_MAX_DECAY_EXPONENT, Float), hours_old / _HALF_LIFE_HOURS),
    )
    recency = cast(_RECENCY_WEIGHT, Float) * func.power(
        cast(0.5, Float), decay_exponent
    )

    return tag_weight + clamped_entity_weight + recency
