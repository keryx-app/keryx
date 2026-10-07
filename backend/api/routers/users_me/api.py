import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.dependencies import get_current_user
from api.routers.users_me.schemas import (
    RegionPreferencesIn,
    RegionsOut,
    TagPreferencesIn,
    TagsOut,
)
from api.services.regions import (
    DuplicateRegionIdsError,
    UnknownRegionsError,
    list_region_preferences,
    set_region_preferences,
)
from api.services.users import (
    DuplicateTagIdsError,
    UnknownTagsError,
    complete_onboarding,
    list_tag_preferences,
    set_tag_preferences,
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
    return RegionsOut(regions=regions)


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
