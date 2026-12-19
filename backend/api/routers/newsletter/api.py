"""Public newsletter endpoints: no login, the signed token is the
credential. The authenticated newsletter settings live in
api/routers/users_me."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.newsletters.service.preferences import (
    unsubscribe_newsletter,
)
from api.platform.database import get_db
from api.routers.newsletter.schemas import NewsletterUnsubscribeOut

router = APIRouter()


@router.post(
    "/unsubscribe",
    status_code=200,
    response_model=NewsletterUnsubscribeOut,
    operation_id="unsubscribeNewsletter",
)
async def unsubscribe(
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """One-click unsubscribe (RFC 8058). Mail clients POST here with a
    `List-Unsubscribe=One-Click` form body, which is ignored."""
    await unsubscribe_newsletter(token, db)
    return NewsletterUnsubscribeOut(unsubscribed=True)
