"""Test-only endpoints that let e2e reach states it has no real inbox to
obtain otherwise -- a valid email-verification token, and a story text
that fills in live on Top stories and the story page. The token lets e2e
exercise the real `POST /auth/verify` endpoint without clicking a real
emailed link. Only
mounted when `AppSettings.enable_test_endpoints` is true
(api/main.py), and gated by `verify_test_api_key` on top of that
(api/dependencies.py) -- unreachable in any environment twice over unless
both are explicitly set."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi_users import exceptions
from fastapi_users.jwt import generate_jwt
from pydantic import BaseModel, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth import UserManager, get_user_manager
from api.dependencies import verify_test_api_key
from api.domains.stories.service.bookmarks import (
    StoryNotFoundError,
    mark_saved_story_seen,
)
from api.domains.stories.service.breaking import record_breaking_verdicts
from api.domains.stories.service.texts import record_story_text
from api.domains.users.service.users import mark_news_seen
from api.platform.database import get_db

router = APIRouter(dependencies=[Depends(verify_test_api_key)])


class VerificationTokenIn(BaseModel):
    email: EmailStr


class VerificationTokenOut(BaseModel):
    token: str


@router.post(
    "/users/verification-token",
    response_model=VerificationTokenOut,
    operation_id="testingGenerateVerificationToken",
)
async def generate_verification_token(
    body: VerificationTokenIn,
    user_manager: UserManager = Depends(get_user_manager),
) -> VerificationTokenOut:
    """Builds the same JWT `UserManager.request_verify` would email to the
    user, without sending an email -- mirrors `BaseUserManager.request_verify`
    exactly (see fastapi_users.manager)."""
    try:
        user = await user_manager.get_by_email(body.email)
    except exceptions.UserNotExists:
        raise HTTPException(status_code=404, detail="User not found")

    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "aud": user_manager.verification_token_audience,
    }
    token = generate_jwt(
        token_data,
        user_manager.verification_token_secret,
        user_manager.verification_token_lifetime_seconds,
    )
    return VerificationTokenOut(token=token)


class LastSeenIn(BaseModel):
    email: EmailStr
    last_seen_at: datetime


@router.post(
    "/users/last-seen",
    status_code=204,
    operation_id="testingSetLastSeen",
)
async def set_last_seen(
    body: LastSeenIn,
    user_manager: UserManager = Depends(get_user_manager),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Sets when the reader last opened News, so e2e can place their
    previous visit between seeded articles and see Top stories' New and
    Updated markers (KER-210) without waiting for real news to arrive."""
    try:
        user = await user_manager.get_by_email(body.email)
    except exceptions.UserNotExists:
        raise HTTPException(status_code=404, detail="User not found")

    await mark_news_seen(user.id, db, now=body.last_seen_at)


class StoryBookmarkSeenIn(BaseModel):
    email: EmailStr
    story_id: str
    seen_at: datetime


@router.post(
    "/story-bookmarks/seen",
    status_code=204,
    operation_id="testingSetStoryBookmarkSeen",
)
async def set_story_bookmark_seen(
    body: StoryBookmarkSeenIn,
    user_manager: UserManager = Depends(get_user_manager),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Sets when the reader last opened a story they saved, so e2e can put
    it before one of the story's seeded updates and see Bookmarked's
    Updated marker (KER-247) without waiting for real news. Does nothing
    when they haven't saved it."""
    try:
        user = await user_manager.get_by_email(body.email)
    except exceptions.UserNotExists:
        raise HTTPException(status_code=404, detail="User not found")
    try:
        await mark_saved_story_seen(user.id, body.story_id, db, now=body.seen_at)
    except StoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class StoryTextIn(BaseModel):
    item_id: str
    headline: str
    summary: str


@router.post(
    "/story-text",
    status_code=204,
    operation_id="testingWriteStoryText",
)
async def write_story_text(
    body: StoryTextIn, db: AsyncSession = Depends(get_db)
) -> None:
    """Writes a story's text and publishes `top_stories.updated`, as
    `generate-story-texts` would, so e2e can watch a pending summary fill in
    without an LLM."""
    await record_story_text(body.item_id, body.headline, body.summary, db)


class BreakingIn(BaseModel):
    update_ids: list[str]
    is_breaking: bool


@router.post(
    "/story-updates/breaking",
    status_code=204,
    operation_id="testingSetBreaking",
)
async def set_breaking(body: BreakingIn, db: AsyncSession = Depends(get_db)) -> None:
    """Flags (or clears) story updates as breaking news, judged now, as
    `flag-breaking-updates` would, so e2e can show the Breaking badge
    without an LLM (KER-266)."""
    await record_breaking_verdicts(
        dict.fromkeys(body.update_ids, body.is_breaking), datetime.now(UTC), db
    )
