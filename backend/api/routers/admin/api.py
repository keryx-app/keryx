from fastapi import APIRouter, Depends

from api.dependencies import verify_admin_access
from api.routers.admin.ingest import router as ingest_router
from api.routers.admin.news_entries import router as news_entries_router
from api.routers.admin.news_feeds import router as news_feeds_router
from api.routers.admin.stories import router as stories_router
from api.routers.admin.tag_categories import router as tag_categories_router
from api.routers.admin.tags import router as tags_router

router = APIRouter(dependencies=[Depends(verify_admin_access)])
router.include_router(ingest_router, prefix="/ingest", tags=["Admin"])
router.include_router(news_entries_router, prefix="/news-entries", tags=["Admin"])
router.include_router(news_feeds_router, prefix="/news-feeds", tags=["Admin"])
router.include_router(stories_router, prefix="/stories", tags=["Admin"])
router.include_router(tag_categories_router, prefix="/tag-categories", tags=["Admin"])
router.include_router(tags_router, prefix="/tags", tags=["Admin"])
