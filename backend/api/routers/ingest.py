from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db

router = APIRouter()


@router.post("")
async def ingest_data(db: AsyncSession = Depends(get_db)):
    return {"message": "Data ingested successfully!"}
