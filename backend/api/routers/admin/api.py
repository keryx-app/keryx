from fastapi import APIRouter, Depends

from api.dependencies import verify_admin_access
from api.routers.admin.ingest import router as ingest_router
from api.routers.admin.news_entries import router as news_entries_router
from api.routers.admin.news_sources import router as news_sources_router
from api.routers.admin.tag_categories import router as tag_categories_router
from api.routers.admin.tags import router as tags_router

router = APIRouter(dependencies=[Depends(verify_admin_access)])
router.include_router(ingest_router, prefix="/ingest", tags=["Admin"])
router.include_router(news_entries_router, prefix="/news-entries", tags=["Admin"])
router.include_router(news_sources_router, prefix="/news-sources", tags=["Admin"])
router.include_router(tag_categories_router, prefix="/tag-categories", tags=["Admin"])
router.include_router(tags_router, prefix="/tags", tags=["Admin"])
