import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.dependencies import get_current_user, get_current_user_id_for_stream
from api.routers.briefings.schemas import (
    BriefingItemOut,
    BriefingOpenedOut,
    BriefingOut,
)
from api.services.briefings import (
    BriefingNotFoundError,
    get_current_briefing,
    open_briefing,
)
from api.services.pubsub import SSE_HEADERS, stream_user_events
from infrastructure.models.user import User

router = APIRouter()


@router.get(
    "/current",
    status_code=200,
    response_model=BriefingOut,
    operation_id="getCurrentBriefing",
)
async def get_current(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    current = await get_current_briefing(user.id, db)
    if current is None:
        raise HTTPException(status_code=404, detail="No briefing yet")
    briefing = current.briefing
    return BriefingOut(
        id=briefing.id,
        window_start=briefing.window_start,
        window_end=briefing.window_end,
        opened_at=briefing.opened_at,
        new_count=current.new_count,
        remaining_count=current.remaining_count,
        items=[BriefingItemOut.model_validate(item) for item in current.items],
    )


@router.post(
    "/{briefing_id}/open",
    status_code=200,
    response_model=BriefingOpenedOut,
    operation_id="openBriefing",
)
async def open_current(
    briefing_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        briefing = await open_briefing(user.id, briefing_id, db)
    except BriefingNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return BriefingOpenedOut(id=briefing.id, opened_at=briefing.opened_at)


@router.get("/subscribe", operation_id="subscribeToBriefingEvents")
async def subscribe(user_id: uuid.UUID = Depends(get_current_user_id_for_stream)):
    """SSE on the reader's `user:{id}:events` channel. Emits
    `briefing.updated` with `{"item_ids": [...]}` when stories in their
    draft or current briefing get new text."""
    return StreamingResponse(
        stream_user_events(user_id),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
