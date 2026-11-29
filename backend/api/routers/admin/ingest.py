import logging
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.news.service.ingestion import ingest_news_entries
from api.domains.news.service.tagging_health import (
    InvalidDateRangeError,
    get_tagging_health,
)
from api.platform.database import get_db
from api.routers.admin.schemas import TaggingHealthOut

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("", status_code=201, operation_id="ingestNews")
async def ingest(db: AsyncSession = Depends(get_db)):
    logger.info("Starting data ingestion...")
    await ingest_news_entries(db)
    logger.info("Data ingestion completed successfully.")
    return {"message": "Data ingested successfully!"}


@router.get(
    "/stats",
    status_code=200,
    response_model=TaggingHealthOut,
    operation_id="adminGetTaggingHealth",
)
async def get_tagging_health_endpoint(
    start_date: date | None = Query(
        None, description="Defaults to 30 days before end_date"
    ),
    end_date: date | None = Query(None, description="Defaults to today"),
    sort_by: Literal["count", "tag_percentage"] | None = Query(
        None, description="Sort the distribution by entry count or tag percentage"
    ),
    sort_dir: Literal["asc", "desc"] = Query(
        "asc", description="Sort direction, ignored when sort_by is unset"
    ),
    db: AsyncSession = Depends(get_db),
):
    try:
        (
            resolved_start,
            resolved_end,
            distribution,
            uncategorized_count,
        ) = await get_tagging_health(
            start_date, end_date, db, sort_by=sort_by, sort_dir=sort_dir
        )
    except InvalidDateRangeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return TaggingHealthOut(
        start_date=resolved_start,
        end_date=resolved_end,
        distribution=distribution,
        uncategorized_count=uncategorized_count,
    )
