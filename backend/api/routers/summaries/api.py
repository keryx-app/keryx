import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.summaries import SummaryItem
from api.database import get_db
from api.dependencies import get_current_user
from api.routers.summaries.schemas import (
    LatestSummaryOut,
    SummaryOut,
    SummaryQuotaOut,
    SummaryTopicOut,
)
from api.services.pubsub import get_redis_client
from api.services.summaries import (
    get_latest_summary_with_staleness,
    trigger_summary_generation,
)
from api.services.summary_quota import SummaryQuotaExceededError, get_summary_quota
from infrastructure.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()

_GET_MESSAGE_TIMEOUT_SECONDS = 30
"""How long a single get_message() call blocks before yielding an SSE
keep-alive comment. Bounds how quickly a dropped connection is noticed by
the server side; the client's own EventSource handles reconnection either
way."""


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
    client = get_redis_client()
    pubsub = client.pubsub()
    await pubsub.subscribe(channel)
    try:
        while True:
            message = await pubsub.get_message(
                ignore_subscribe_messages=True, timeout=_GET_MESSAGE_TIMEOUT_SECONDS
            )
            if message is not None:
                yield f"data: {message['data']}\n\n"
            else:
                yield ": keep-alive\n\n"
    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()


@router.get("/subscribe", operation_id="subscribeToSummaryEvents")
async def subscribe(user: User = Depends(get_current_user)):
    channel = f"user:{user.id}:summaries"
    return StreamingResponse(_event_stream(channel), media_type="text/event-stream")
