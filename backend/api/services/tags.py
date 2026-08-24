import logging
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import count_news_entries_by_classification_status
from api.crud.tags import (
    TagCategoryItem,
    TagDistributionItem,
    TagItem,
    TagWithCategoryItem,
    delete_tag,
    delete_tag_category,
    insert_tag,
    insert_tag_category,
    select_tag_by_id,
    select_tag_by_title,
    select_tag_categories,
    select_tag_category_by_id,
    select_tag_category_by_name,
    select_tag_distribution,
    select_tags,
    select_tags_by_category_id,
    select_tags_with_category,
    update_tag,
    update_tag_category,
)
from infrastructure.models.news import ClassificationStatus

logger = logging.getLogger(__name__)

_TAGGING_HEALTH_DEFAULT_WINDOW_DAYS = 30


class TagCategoryNotFoundError(ValueError):
    def __init__(self, tag_category_id: str):
        self.tag_category_id = tag_category_id
        super().__init__(f"Unknown tag category id: {tag_category_id}")


class DuplicateTagCategoryNameError(ValueError):
    def __init__(self, name: str):
        self.name = name
        super().__init__(f"Tag category name already exists: {name}")


class TagCategoryInUseError(ValueError):
    def __init__(self, tag_category_id: str):
        self.tag_category_id = tag_category_id
        super().__init__(f"Tag category still has tags assigned: {tag_category_id}")


class TagNotFoundError(ValueError):
    def __init__(self, tag_id: str):
        self.tag_id = tag_id
        super().__init__(f"Unknown tag id: {tag_id}")


class DuplicateTagTitleError(ValueError):
    def __init__(self, title: str):
        self.title = title
        super().__init__(f"Tag title already exists: {title}")


class InvalidDateRangeError(ValueError):
    def __init__(self, start_date: date, end_date: date):
        self.start_date = start_date
        self.end_date = end_date
        super().__init__(f"start_date {start_date} is after end_date {end_date}")


async def list_tag_categories(db: AsyncSession) -> list[TagCategoryItem]:
    return await select_tag_categories(db)


async def get_tag_category(tag_category_id: str, db: AsyncSession) -> TagCategoryItem:
    category = await select_tag_category_by_id(tag_category_id, db)
    if category is None:
        raise TagCategoryNotFoundError(tag_category_id)
    return category


async def register_tag_category(name: str, db: AsyncSession) -> TagCategoryItem:
    existing = await select_tag_category_by_name(name, db)
    if existing is not None:
        raise DuplicateTagCategoryNameError(name)
    return await insert_tag_category(name, db)


async def modify_tag_category(
    tag_category_id: str, name: str, db: AsyncSession
) -> TagCategoryItem:
    category = await select_tag_category_by_id(tag_category_id, db)
    if category is None:
        raise TagCategoryNotFoundError(tag_category_id)

    existing = await select_tag_category_by_name(name, db)
    if existing is not None and existing.id != tag_category_id:
        raise DuplicateTagCategoryNameError(name)

    return await update_tag_category(tag_category_id, name, db)


async def remove_tag_category(tag_category_id: str, db: AsyncSession) -> None:
    category = await select_tag_category_by_id(tag_category_id, db)
    if category is None:
        raise TagCategoryNotFoundError(tag_category_id)

    tags_in_category = await select_tags_by_category_id(tag_category_id, db)
    if tags_in_category:
        raise TagCategoryInUseError(tag_category_id)

    await delete_tag_category(tag_category_id, db)


async def list_tags(db: AsyncSession) -> list[TagItem]:
    return await select_tags(db)


async def list_tags_with_category(db: AsyncSession) -> list[TagWithCategoryItem]:
    return await select_tags_with_category(db)


async def get_tag(tag_id: str, db: AsyncSession) -> TagItem:
    tag = await select_tag_by_id(tag_id, db)
    if tag is None:
        raise TagNotFoundError(tag_id)
    return tag


async def register_tag(title: str, category_id: str, db: AsyncSession) -> TagItem:
    category = await select_tag_category_by_id(category_id, db)
    if category is None:
        raise TagCategoryNotFoundError(category_id)

    existing = await select_tag_by_title(title, db)
    if existing is not None:
        raise DuplicateTagTitleError(title)

    return await insert_tag(title, category_id, db)


async def modify_tag(
    tag_id: str, title: str, category_id: str, db: AsyncSession
) -> TagItem:
    tag = await select_tag_by_id(tag_id, db)
    if tag is None:
        raise TagNotFoundError(tag_id)

    category = await select_tag_category_by_id(category_id, db)
    if category is None:
        raise TagCategoryNotFoundError(category_id)

    existing = await select_tag_by_title(title, db)
    if existing is not None and existing.id != tag_id:
        raise DuplicateTagTitleError(title)

    return await update_tag(tag_id, title, category_id, db)


async def remove_tag(tag_id: str, db: AsyncSession) -> None:
    tag = await select_tag_by_id(tag_id, db)
    if tag is None:
        raise TagNotFoundError(tag_id)
    await delete_tag(tag_id, db)


def _attach_category_percentages(
    distribution: list[TagDistributionItem],
) -> list[TagDistributionItem]:
    """Sets each item's `category_percentage` to its category's share of
    `total` (the sum of every item's `count`), rounded to 1 decimal place.
    All tags in the same category get the same value. `total == 0` (an
    empty or all-zero distribution) sets every percentage to 0.0 rather
    than dividing by zero.
    """
    total = sum(item.count for item in distribution)
    category_totals: dict[str, int] = {}
    for item in distribution:
        category_totals[item.category_id] = (
            category_totals.get(item.category_id, 0) + item.count
        )
    return [
        item.model_copy(
            update={
                "category_percentage": (
                    round(category_totals[item.category_id] / total * 100, 1)
                    if total > 0
                    else 0.0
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
    in SQL -- see its docstring. `sort_by="category_percentage"` can't be:
    the percentage is only known after `_attach_category_percentages` runs
    on the full distribution, so that case fetches the default
    (category/tag alphabetical) order from `select_tag_distribution` and is
    sorted by percentage afterward, in Python, here. Either way `sort_dir`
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
    distribution = _attach_category_percentages(distribution)
    if sort_by == "category_percentage":
        distribution = sorted(
            distribution,
            key=lambda item: item.category_percentage,
            reverse=sort_dir == "desc",
        )
    uncategorized_count = await count_news_entries_by_classification_status(
        ClassificationStatus.UNCATEGORIZED, range_start, range_end, db
    )
    return resolved_start, resolved_end, distribution, uncategorized_count
