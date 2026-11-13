import logging
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.summaries import SummaryItem
from api.database import get_db
from api.dependencies import get_current_user, get_current_user_id_for_stream
from api.routers.summaries.schemas import (
    LatestSummaryOut,
    SummaryOut,
    SummaryQuotaOut,
    SummaryTopicOut,
)
from api.services.pubsub import SSE_HEADERS, stream_channel
from api.services.summaries import (
    get_latest_summary_with_staleness,
    trigger_summary_generation,
)
from api.services.summary_quota import SummaryQuotaExceededError, get_summary_quota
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
    try:
        summary = await trigger_summary_generation(user.id, db)
    except SummaryQuotaExceededError as error:
        raise HTTPException(
            status_code=429,
            detail={
                "message": "Monthly summary limit reached",
                "used": error.quota.used,
                "limit": error.quota.limit,
                "resets_at": error.quota.resets_at.isoformat(),
            },
        ) from error
    return _to_summary_out(summary, is_stale=False, stale_reasons=[])


@router.get(
    "/latest",
    status_code=200,
    response_model=LatestSummaryOut,
    operation_id="getLatestSummary",
)
async def get_latest(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    summary, stale_reasons = await get_latest_summary_with_staleness(user.id, db)
    quota = await get_summary_quota(user.id, db)
    return LatestSummaryOut(
        summary=None
        if summary is None
        else _to_summary_out(
            summary,
            is_stale=bool(stale_reasons),
            stale_reasons=[r.value for r in stale_reasons],
        ),
        quota=SummaryQuotaOut(**quota.model_dump()),
    )


async def _event_stream(channel: str) -> AsyncIterator[str]:
    async for data in stream_channel(channel):
        yield f"data: {data}\n\n" if data is not None else ": keep-alive\n\n"


@router.get("/subscribe", operation_id="subscribeToSummaryEvents")
async def subscribe(user_id: uuid.UUID = Depends(get_current_user_id_for_stream)):
    channel = f"user:{user_id}:summaries"
    return StreamingResponse(
        _event_stream(channel),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
