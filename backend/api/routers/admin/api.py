from fastapi import APIRouter, Depends

from api.dependencies import verify_admin_api_key
from api.routers.admin.ingest import router as ingest_router

router = APIRouter(dependencies=[Depends(verify_admin_api_key)])
router.include_router(ingest_router, prefix="/ingest", tags=["Admin"])
