import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.taxonomy.service.tags import list_tags_with_category
from api.domains.users.crud.users import (
    replace_user_tag_preferences,
    select_active_user_ids,
    select_muted_tag_ids,
    select_user_by_id,
    select_user_tag_preferences,
    set_user_onboarding_completed,
    update_user_last_seen_at,
)
from api.domains.users.types import TagPreferenceItem
from api.platform.errors import BadRequestError
from infrastructure.models.user import TagPreference, User

logger = logging.getLogger(__name__)


class UnknownTagsError(BadRequestError):
    def __init__(self, unknown_ids: set[str]):
        self.unknown_ids = unknown_ids
        super().__init__(f"Unknown tag ids: {sorted(unknown_ids)}")


class DuplicateTagIdsError(BadRequestError):
    def __init__(self, duplicate_ids: set[str]):
        self.duplicate_ids = duplicate_ids
        super().__init__(f"Duplicate tag ids: {sorted(duplicate_ids)}")


async def list_tag_preferences(
    user_id: uuid.UUID, db: AsyncSession
) -> list[TagPreferenceItem]:
    tags = await list_tags_with_category(db)
    overrides = await select_user_tag_preferences(user_id, db)
    return [
        TagPreferenceItem(
            id=tag.id,
            title=tag.title,
            category=tag.category,
            preference=overrides.get(tag.id, TagPreference.NORMAL),
        )
        for tag in tags
    ]


async def complete_onboarding(user_id: uuid.UUID, db: AsyncSession) -> None:
    """Record that the user has finished (or skipped) onboarding. The router
    then synchronously (re)builds their feed cache.
    `complete_onboarding` is called from the last onboarding step,
    `/onboarding/regions`, on both its "Save & finish" and "Skip for now" paths (see
    frontend/src/routes/onboarding/regions.tsx and
    frontend/src/features/user/api/mutations/useCompleteOnboardingMutation.ts,
    which invalidates and immediately refetches `/news` right after
    either), so that refresh is what guarantees a brand-new user's feed cache
    exists before their first `/news` call.
    """
    await set_user_onboarding_completed(user_id, db)


async def set_tag_preferences(
    user_id: uuid.UUID,
    requested: list[tuple[str, TagPreference]],
    db: AsyncSession,
) -> list[TagPreferenceItem]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for tag_id, _ in requested:
        if tag_id in seen:
            duplicates.add(tag_id)
        seen.add(tag_id)
    if duplicates:
        raise DuplicateTagIdsError(duplicates)

    known_ids = {tag.id for tag in await list_tags_with_category(db)}
    unknown = seen - known_ids
    if unknown:
        raise UnknownTagsError(unknown)

    await replace_user_tag_preferences(user_id, dict(requested), db)
    return await list_tag_preferences(user_id, db)


async def mark_news_seen(
    user_id: uuid.UUID, db: AsyncSession, now: datetime | None = None
) -> datetime | None:
    """Stamps the reader's visit to News and returns their previous visit,
    or None on their first. Top stories compares stories against it to mark
    them New or Updated."""
    return await update_user_last_seen_at(user_id, now or datetime.now(UTC), db)


async def list_active_user_ids(since: datetime, db: AsyncSession) -> list[uuid.UUID]:
    """Users who logged in at or after `since` (see `select_active_user_ids`)."""
    return await select_active_user_ids(since, db)


async def muted_tag_ids(user_id: uuid.UUID, db: AsyncSession) -> list[str]:
    """Ids of the tags the reader muted."""
    return await select_muted_tag_ids(user_id, db)


async def get_user(user_id: uuid.UUID, db: AsyncSession) -> User | None:
    """The user with this id, or None."""
    return await select_user_by_id(user_id, db)
