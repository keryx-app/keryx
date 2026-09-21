import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.summaries import SummaryItem
from api.database import get_db
from api.dependencies import get_current_user
from api.routers.summaries.schemas import SummaryOut, SummaryTopicOut
from api.services.summaries import (
    get_latest_summary_with_staleness,
    trigger_summary_generation,
)
from infrastructure.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()


def _to_summary_out(
    item: SummaryItem, is_stale: bool, stale_reasons: list[str]
) -> SummaryOut:
    return SummaryOut(
        id=item.id,
        status=item.status,
        window_start=item.window_start,
        window_end=item.window_end,
        error=item.error,
        created_at=item.created_at,
        completed_at=item.completed_at,
        topics=[SummaryTopicOut.model_validate(topic) for topic in item.topics],
        is_stale=is_stale,
        stale_reasons=stale_reasons,
    )


@router.post(
    "", status_code=202, response_model=SummaryOut, operation_id="createSummary"
)
async def create_summary(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    summary = await trigger_summary_generation(user.id, db)
    return _to_summary_out(summary, is_stale=False, stale_reasons=[])


@router.get(
    "/latest",
    status_code=200,
    response_model=SummaryOut,
    operation_id="getLatestSummary",
)
async def get_latest(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    summary, stale_reasons = await get_latest_summary_with_staleness(user.id, db)
    if summary is None:
        raise HTTPException(status_code=404, detail="No summary found")
    return _to_summary_out(
        summary,
        is_stale=bool(stale_reasons),
        stale_reasons=[r.value for r in stale_reasons],
    )
