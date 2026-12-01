import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_user
from api.domains.newsletters.service.preferences import (
    disable_newsletter,
    get_newsletter_preference,
    update_newsletter_preference,
)
from api.domains.ranking.service.feed import refresh_after_settings_change
from api.domains.users.service.entity_preferences import (
    UnknownEntityError,
    clear_entity_rule,
    list_entity_rules,
    set_entity_rule,
)
from api.domains.users.service.feed_settings import (
    get_feed_settings,
    set_feed_settings,
)
from api.domains.users.service.region_preferences import (
    DuplicateRegionIdsError,
    UnknownRegionsError,
    list_region_preferences,
    set_region_preferences,
)
from api.domains.users.service.users import (
    DuplicateTagIdsError,
    UnknownTagsError,
    complete_onboarding,
    list_tag_preferences,
    mark_news_seen,
    set_tag_preferences,
)
from api.domains.users.types import EntityPreferenceItem
from api.platform.database import get_db
from api.routers.users_me.schemas import (
    EntityRefOut,
    EntityRuleIn,
    EntityRuleOut,
    EntityRulesOut,
    FeedSettingsIn,
    FeedSettingsOut,
    NewsletterPreferenceIn,
    NewsletterPreferenceOut,
    RegionPreferencesIn,
    RegionsOut,
    SeenOut,
    TagPreferencesIn,
    TagsOut,
)
from infrastructure.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "/tags",
    status_code=200,
    response_model=TagsOut,
    operation_id="listMyTags",
)
async def list_my_tags(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    tags = await list_tag_preferences(user.id, db)
    return TagsOut(tags=tags)


@router.put(
    "/tags",
    status_code=200,
    response_model=TagsOut,
    operation_id="updateMyTags",
)
async def update_my_tags(
    payload: TagPreferencesIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        tags = await set_tag_preferences(
            user.id,
            [(item.tag_id, item.preference) for item in payload.preferences],
            db,
        )
    except (UnknownTagsError, DuplicateTagIdsError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await refresh_after_settings_change(user.id, db)
    return TagsOut(tags=tags)


@router.get(
    "/regions",
    status_code=200,
    response_model=RegionsOut,
    operation_id="listMyRegions",
)
async def list_my_regions(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    regions = await list_region_preferences(user.id, db)
    return RegionsOut(regions=regions)


@router.put(
    "/regions",
    status_code=200,
    response_model=RegionsOut,
    operation_id="updateMyRegions",
)
async def update_my_regions(
    payload: RegionPreferencesIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        regions = await set_region_preferences(
            user.id,
            [(item.region_id, item.preference) for item in payload.preferences],
            db,
        )
    except (UnknownRegionsError, DuplicateRegionIdsError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await refresh_after_settings_change(user.id, db)
    return RegionsOut(regions=regions)


def _entity_rule_out(item: EntityPreferenceItem) -> EntityRuleOut:
    return EntityRuleOut(
        entity=EntityRefOut(id=item.entity_id, name=item.entity_name),
        rule=item.rule,
        updated_at=item.updated_at,
    )


@router.get(
    "/entities",
    status_code=200,
    response_model=EntityRulesOut,
    operation_id="listMyEntities",
)
async def list_my_entities(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    items = await list_entity_rules(user.id, db)
    return EntityRulesOut(entities=[_entity_rule_out(item) for item in items])


@router.put(
    "/entities/{entity_id}",
    status_code=200,
    response_model=EntityRuleOut,
    operation_id="updateMyEntity",
)
async def update_my_entity(
    entity_id: str,
    payload: EntityRuleIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        item = await set_entity_rule(user.id, entity_id, payload.rule, db)
    except UnknownEntityError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await refresh_after_settings_change(user.id, db)
    return _entity_rule_out(item)


@router.delete(
    "/entities/{entity_id}",
    status_code=204,
    operation_id="deleteMyEntity",
)
async def delete_my_entity(
    entity_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    try:
        removed = await clear_entity_rule(user.id, entity_id, db)
    except UnknownEntityError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if removed:
        await refresh_after_settings_change(user.id, db)


@router.get(
    "/newsletter",
    status_code=200,
    response_model=NewsletterPreferenceOut | None,
    operation_id="getMyNewsletter",
)
async def get_my_newsletter(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    preference = await get_newsletter_preference(user.id, db)
    if preference is None:
        return None
    return NewsletterPreferenceOut.model_validate(preference)


@router.put(
    "/newsletter",
    status_code=200,
    response_model=NewsletterPreferenceOut,
    operation_id="updateMyNewsletter",
)
async def update_my_newsletter(
    payload: NewsletterPreferenceIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    preference = await update_newsletter_preference(
        user.id,
        payload.frequency,
        payload.send_hour,
        payload.weekday,
        payload.timezone,
        db,
    )
    return NewsletterPreferenceOut.model_validate(preference)


@router.delete(
    "/newsletter",
    status_code=204,
    operation_id="deleteMyNewsletter",
)
async def delete_my_newsletter(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await disable_newsletter(user.id, db)


@router.get(
    "/feed-settings",
    status_code=200,
    response_model=FeedSettingsOut,
    operation_id="getMyFeedSettings",
)
async def get_my_feed_settings(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    return FeedSettingsOut.model_validate(await get_feed_settings(user.id, db))


@router.put(
    "/feed-settings",
    status_code=200,
    response_model=FeedSettingsOut,
    operation_id="updateMyFeedSettings",
)
async def update_my_feed_settings(
    payload: FeedSettingsIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Saves the settings sent. Rebuilds the feed when that changes how it's
    scored (Include breaking news); Hide paywalled filters when it's read."""
    result = await set_feed_settings(
        user.id,
        db,
        hide_paywalled=payload.hide_paywalled,
        include_breaking_news=payload.include_breaking_news,
    )
    if result.changes_ranking:
        await refresh_after_settings_change(user.id, db)
    return FeedSettingsOut.model_validate(result.settings)


@router.post(
    "/onboarding",
    status_code=204,
    operation_id="completeOnboarding",
)
async def complete_my_onboarding(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await complete_onboarding(user.id, db)
    await refresh_after_settings_change(user.id, db)


@router.post(
    "/seen",
    status_code=200,
    response_model=SeenOut,
    operation_id="markNewsSeen",
)
async def create_my_seen_stamp(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Stamps the reader's visit to News and returns their previous visit,
    or null on the first."""
    return SeenOut(previous_seen_at=await mark_news_seen(user.id, db))
