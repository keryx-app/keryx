"""Test-only endpoints that let e2e reach states it has no real inbox to
obtain otherwise -- currently just a valid email-verification token, so e2e
can exercise the real `POST /auth/verify` endpoint without clicking a real
emailed link. Only mounted when `AppSettings.enable_test_endpoints` is true
(api/main.py), and gated by `verify_test_api_key` on top of that
(api/dependencies.py) -- unreachable in any environment twice over unless
both are explicitly set."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi_users import exceptions
from fastapi_users.jwt import generate_jwt
from pydantic import BaseModel, EmailStr

from api.auth import UserManager, get_user_manager
from api.dependencies import verify_test_api_key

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
