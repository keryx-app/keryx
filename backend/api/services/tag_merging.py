"""Business logic for KER-145's one-off tag-consolidation migration
(scripts/merge_tags.py): folding several overly-granular `Tag` rows into
one broader tag per merge group, and removing a tag entirely with no
replacement.

Every function here is safe to call repeatedly against the same database --
each step is guarded by a lookup against current state, so re-running after
an interruption (e.g. mid-way through a production run) converges to the
same end state instead of erroring or duplicating work.
"""

import logging
import uuid  # noqa: TC003 -- only a local-variable annotation; not worth a TYPE_CHECKING block
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.users import (
    delete_tag_preferences_for_tags,
    select_tag_preferences_for_tags,
    upsert_tag_preference,
)
from api.services.tags import (
    list_tag_categories,
    list_tags,
    modify_tag_category,
    register_tag,
    register_tag_category,
)
from infrastructure.models.user import TagPreference

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MergeGroup:
    """One group of overly-granular tags to consolidate into `target_title`,
    under `target_category_name`.

    `rename_category_from`, if set, is an existing `TagCategory` name to
    rename to `target_category_name` before the target tag is created (the
    World -> International Affairs rename). On a re-run the old name is
    simply absent -- already renamed -- so the rename is skipped; see
    `_ensure_target_category_id`.
    """

    name: str
    source_titles: list[str]
    target_title: str
    target_category_name: str
    rename_category_from: str | None = None


MERGE_GROUPS: list[MergeGroup] = [
    MergeGroup(
        name="Politics",
        source_titles=["US Politics", "UK Politics", "Europe Politics"],
        target_title="Politics",
        target_category_name="Politics",
    ),
    MergeGroup(
        name="International Affairs",
        source_titles=[
            "Middle East",
            "Ukraine Russia",
            "Asia Pacific",
            "Africa",
            "Latin America",
        ],
        target_title="International Affairs",
        target_category_name="International Affairs",
        rename_category_from="World",
    ),
]


async def _ensure_target_category_id(group: MergeGroup, db: AsyncSession) -> str:
    categories_by_name = {
        category.name: category for category in await list_tag_categories(db)
    }

    if group.rename_category_from is not None:
        old_category = categories_by_name.get(group.rename_category_from)
        if old_category is not None:
            renamed = await modify_tag_category(
                old_category.id, group.target_category_name, db
            )
            logger.info(
                "Renamed tag category %s -> %s",
                group.rename_category_from,
                group.target_category_name,
            )
            return renamed.id

    existing = categories_by_name.get(group.target_category_name)
    if existing is not None:
        return existing.id

    created = await register_tag_category(group.target_category_name, db)
    logger.info("Created tag category: %s", group.target_category_name)
    return created.id


async def _ensure_target_tag_id(
    target_title: str, category_id: str, db: AsyncSession
) -> str:
    existing_by_title = {tag.title: tag for tag in await list_tags(db)}
    existing = existing_by_title.get(target_title)
    if existing is not None:
        return existing.id

    created = await register_tag(target_title, category_id, db)
    logger.info("Created tag: %s", target_title)
    return created.id


async def _merge_tag_preferences(
    source_tag_ids: list[str], target_tag_id: str, group_name: str, db: AsyncSession
) -> None:
    """Resolves and writes each affected user's merged preference onto
    `target_tag_id`, then clears every source row.

    Per KER-145: a user with no non-normal preference among their source
    rows gets no merged row (absence = normal); a user with exactly one of
    `muted`/`priority` among their source rows carries that value over; a
    user with *both* `muted` and `priority` among their source rows is a
    conflict this script can't safely auto-resolve -- that's logged (user
    id + merge group) for manual review, and left at `normal` (no merged
    row written) in the meantime.
    """
    rows = await select_tag_preferences_for_tags(source_tag_ids, db)
    preferences_by_user: dict[uuid.UUID, set[TagPreference]] = {}
    for user_id, _tag_id, preference in rows:
        preferences_by_user.setdefault(user_id, set()).add(preference)

    for user_id, preferences in preferences_by_user.items():
        if TagPreference.MUTED in preferences and TagPreference.PRIORITY in preferences:
            logger.warning(
                "Conflicting tag preferences for merge group %r: user %s has "
                "both muted and priority among %s -- leaving at normal, "
                "needs manual review",
                group_name,
                user_id,
                source_tag_ids,
            )
            continue

        non_normal = preferences - {TagPreference.NORMAL}
        if len(non_normal) == 1:
            [resolved] = non_normal
            await upsert_tag_preference(user_id, target_tag_id, resolved, db)

    await delete_tag_preferences_for_tags(source_tag_ids, db)
