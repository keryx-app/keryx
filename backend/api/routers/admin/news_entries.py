import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import PaginationParams
from api.domains.news.service.entries import (
    IncompatibleFilterError,
    list_news_entries_admin,
)
from api.platform.database import get_db
from api.routers.admin.schemas import AdminNewsEntriesOut
from api.routers.news.schemas import PaginationOut

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "",
    status_code=200,
    response_model=AdminNewsEntriesOut,
    operation_id="adminListNewsEntries",
)
async def list_news_entries_endpoint(
    tag_id: str | None = Query(None),
    feed_id: str | None = Query(None, description="Filter by publisher"),
    uncategorized: bool = Query(
        False, description="Only entries with classification_status=uncategorized"
    ),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
):
    try:
        items, total = await list_news_entries_admin(
            tag_id, feed_id, uncategorized, pagination.limit, pagination.offset, db
        )
    except IncompatibleFilterError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return AdminNewsEntriesOut(
        items=items,
        pagination=PaginationOut(
            total=total, limit=pagination.limit, offset=pagination.offset
        ),
    )
