import logging

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.services.news import ingest_news_entries

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("", status_code=201, operation_id="ingestNews")
async def ingest(db: AsyncSession = Depends(get_db)):
    logger.info("Starting data ingestion...")
    await ingest_news_entries(db)
    logger.info("Data ingestion completed successfully.")
    return {"message": "Data ingested successfully!"}
