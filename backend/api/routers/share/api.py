from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.service.share import (
    get_story_share_card,
    render_share_not_found_page,
    render_story_share_page,
)
from api.platform.database import get_db
from api.platform.settings import get_email_settings

router = APIRouter()

# Short enough that a renamed story's preview catches up within minutes.
CACHE_CONTROL = "public, max-age=300"


@router.get("/{story_id}", response_class=HTMLResponse, include_in_schema=False)
async def get_story_share_page(
    story_id: str, db: AsyncSession = Depends(get_db)
) -> HTMLResponse:
    """A story's share page: link-preview tags for messaging apps, then a
    redirect to the story in the app. Public: preview fetchers aren't
    signed in."""
    frontend_url = get_email_settings().frontend_url
    card = await get_story_share_card(story_id, db)
    if card is None:
        return HTMLResponse(
            render_share_not_found_page(frontend_url=frontend_url),
            status_code=404,
            headers={"Cache-Control": CACHE_CONTROL},
        )
    return HTMLResponse(
        render_story_share_page(card, frontend_url=frontend_url),
        headers={"Cache-Control": CACHE_CONTROL},
    )
