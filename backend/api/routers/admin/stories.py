import logging

from fastapi import APIRouter, HTTPException

from api.services.story_resplit import request_story_resplit

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/resplit", status_code=202, operation_id="adminResplitStories")
async def resplit_stories():
    """Starts the background job that re-splits the last 30 days of stories
    into updates (KER-223)."""
    try:
        await request_story_resplit()
    except Exception as exc:
        logger.exception("Failed to request the story re-split")
        raise HTTPException(
            status_code=503, detail="Could not start the re-split"
        ) from exc
    return {"message": "Story re-split started"}
