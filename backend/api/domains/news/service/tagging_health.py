"""Tagging health for the admin dashboard (per-tag distribution and the
uncategorized count over a date range), and unlinking a tag from every entry
-- the `unlink_tag` callback `api.domains.taxonomy.remove_tag` needs."""

import logging
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.news.crud.entries import count_news_entries_by_classification_status
from api.domains.news.crud.entry_tags import (
    delete_news_entry_tags_for_tag,
    select_tag_distribution,
)
from api.domains.news.types import TagDistributionItem
from api.platform.errors import InvalidInputError
from infrastructure.models.news import ClassificationStatus

logger = logging.getLogger(__name__)

_TAGGING_HEALTH_DEFAULT_WINDOW_DAYS = 30


class InvalidDateRangeError(InvalidInputError):
    def __init__(self, start_date: date, end_date: date):
        self.start_date = start_date
        self.end_date = end_date
        super().__init__(f"start_date {start_date} is after end_date {end_date}")


def _attach_tag_percentages(
    distribution: list[TagDistributionItem],
) -> list[TagDistributionItem]:
    """Sets each item's `tag_percentage` to that tag's own `count` as a
    share of `total` (the sum of every item's `count` in the distribution),
    rounded to 1 decimal place. This is deliberately per-tag, not
    per-category -- an earlier version aggregated by category so every tag
    in a category shared its category's combined percentage, which meant a
    tag with `count=0` in an otherwise-active category displayed a
    misleadingly non-zero percentage. `total == 0` (an empty or all-zero
    distribution) sets every percentage to 0.0 rather than dividing by
    zero.
    """
    total = sum(item.count for item in distribution)
    return [
        item.model_copy(
            update={
                "tag_percentage": (
                    round(item.count / total * 100, 1) if total > 0 else 0.0
                )
            }
        )
        for item in distribution
    ]


async def get_tagging_health(
    start_date: date | None,
    end_date: date | None,
    db: AsyncSession,
    sort_by: str | None = None,
    sort_dir: str = "asc",
) -> tuple[date, date, list[TagDistributionItem], int]:
    """Resolves the (possibly omitted) date range -- defaulting to the last
    `_TAGGING_HEALTH_DEFAULT_WINDOW_DAYS` days ending today when either side
    is missing -- then returns it alongside the per-tag distribution and the
    count of entries left `UNCATEGORIZED` within that range, both computed
    against the same resolved range so the two numbers always describe the
    same window. `date`/`news_entries.date` are both calendar dates; the
    range is widened to the full first/last day (00:00:00 to 23:59:59.999999
    UTC) before querying, since `news_entries.date` is a timestamp.

    `sort_by="count"` is forwarded to `select_tag_distribution` and sorted
    in SQL -- see its docstring. `sort_by="tag_percentage"` can't be: the
    percentage is only known after `_attach_tag_percentages` runs on the
    full distribution, so that case fetches the default (category/tag
    alphabetical) order from `select_tag_distribution` and is sorted by
    percentage afterward, in Python, here. Either way `sort_dir`
    ("asc"/"desc") controls direction, and any other `sort_by` (including
    the default `None`) leaves the alphabetical order untouched.
    """
    resolved_end = end_date or date.today()
    resolved_start = start_date or resolved_end - timedelta(
        days=_TAGGING_HEALTH_DEFAULT_WINDOW_DAYS
    )
    if resolved_start > resolved_end:
        raise InvalidDateRangeError(resolved_start, resolved_end)

    range_start = datetime.combine(resolved_start, time.min, tzinfo=UTC)
    range_end = datetime.combine(resolved_end, time.max, tzinfo=UTC)
    sql_sort_by = sort_by if sort_by == "count" else None
    distribution = await select_tag_distribution(
        range_start, range_end, db, sort_by=sql_sort_by, sort_dir=sort_dir
    )
    distribution = _attach_tag_percentages(distribution)
    if sort_by == "tag_percentage":
        distribution = sorted(
            distribution,
            key=lambda item: item.tag_percentage,
            reverse=sort_dir == "desc",
        )
    uncategorized_count = await count_news_entries_by_classification_status(
        ClassificationStatus.UNCATEGORIZED, range_start, range_end, db
    )
    return resolved_start, resolved_end, distribution, uncategorized_count


async def unlink_tag_from_news_entries(tag_id: str, db: AsyncSession) -> None:
    """The `unlink_tag` callback for `api.domains.taxonomy.remove_tag`. Doesn't
    commit; the tag delete that follows does."""
    await delete_news_entry_tags_for_tag(tag_id, db)
