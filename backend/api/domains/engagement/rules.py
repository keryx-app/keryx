"""Rules that turn a reader's article opens into entity weights (KER-197).

Pure functions, no I/O. The counting happens in SQL
(`api.domains.engagement.crud.reader_events.select_entity_open_stats`), the
orchestration in
`api.domains.engagement.service.entity_signals`. This docstring is the source of truth
for the
formula and its constants, which get tuned.

For one reader and one entity, over the last `WINDOW_DAYS` days:

    lift   = (entity_opens / total_opens) / (entity_articles / total_articles)
    rarity = ln(total_articles / entity_articles)
    raw    = ln(lift) * rarity
    weight = MAX_ENTITY_WEIGHT * (1 - exp(-raw / WEIGHT_SCALE))

- `entity_opens`: distinct articles the reader opened that mention the entity
- `total_opens`: distinct articles the reader opened
- `entity_articles`: articles published in the window that mention it
- `total_articles`: every article published in the window

An entity gets a weight only when it passes the threshold, meaning it was
opened across at least `MIN_STORIES` different stories (a news group, or the
entry itself when it has no group) with the first and last open at least
`MIN_SPAN` apart, and only when the reader opens it more than its base rate
(`lift > 1`). Lift is 0 when there's no baseline (no opens, or no article in
the window mentions the entity), and rarity is 0 for an entity in every
article, so both give no weight.

A weight is in (0, MAX_ENTITY_WEIGHT]. Scoring sums the weights of an entry's
entities and caps the sum at 0.3 (`api/domains/ranking/crud/scoring.py`), well below an
explicit Follow's +1.
"""

import math
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Protocol

WINDOW_DAYS = 30
MIN_STORIES = 3
MIN_SPAN = timedelta(days=14)
MAX_ENTITY_WEIGHT = 0.15
WEIGHT_SCALE = 10.0


class EntityOpenStats(Protocol):
    entity_id: str
    opened_entries: int
    stories: int
    first_opened_at: datetime
    last_opened_at: datetime
    published_entries: int


def lift(
    entity_opens: int, total_opens: int, entity_articles: int, total_articles: int
) -> float:
    """How much more often the reader opens the entity than it's published.
    0.0 when there's no baseline. See the module docstring."""
    if total_opens <= 0 or entity_articles <= 0 or total_articles <= 0:
        return 0.0
    return (entity_opens / total_opens) / (entity_articles / total_articles)


def rarity(entity_articles: int, total_articles: int) -> float:
    """Inverse document frequency, `ln(total / entity)`. 0.0 without
    articles."""
    if entity_articles <= 0 or total_articles <= 0:
        return 0.0
    return math.log(total_articles / entity_articles)


def passes_threshold(
    stories: int, first_opened_at: datetime, last_opened_at: datetime
) -> bool:
    """At least `MIN_STORIES` different stories, opened over at least
    `MIN_SPAN`."""
    return stories >= MIN_STORIES and last_opened_at - first_opened_at >= MIN_SPAN


def entity_weight(lift_value: float, rarity_value: float) -> float:
    """The stored weight for one entity, or 0.0 when it gets none. See the
    module docstring."""
    if lift_value <= 1.0 or rarity_value <= 0.0:
        return 0.0
    raw = math.log(lift_value) * rarity_value
    return MAX_ENTITY_WEIGHT * (1.0 - math.exp(-raw / WEIGHT_SCALE))


def weights_from_open_stats(
    stats: Sequence[EntityOpenStats], total_opens: int, total_articles: int
) -> dict[str, float]:
    """Entity id -> weight for every entity in `stats` that passes the
    threshold and has a positive weight."""
    weights: dict[str, float] = {}
    for row in stats:
        if not passes_threshold(row.stories, row.first_opened_at, row.last_opened_at):
            continue
        weight = entity_weight(
            lift(
                row.opened_entries, total_opens, row.published_entries, total_articles
            ),
            rarity(row.published_entries, total_articles),
        )
        if weight > 0.0:
            weights[row.entity_id] = weight
    return weights
