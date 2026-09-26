import logging
import uuid

from fastapi import Depends, Request
from fastapi_users import BaseUserManager, FastAPIUsers, UUIDIDMixin
from fastapi_users.authentication import (
    AuthenticationBackend,
    CookieTransport,
)
from fastapi_users.authentication.strategy.db import (
    AccessTokenDatabase,
    DatabaseStrategy,
)
from fastapi_users_db_sqlalchemy import SQLAlchemyUserDatabase

from api.database import AccessToken, User, get_access_token_db, get_user_db
from api.services.email import send_email
from api.settings import get_auth_settings, get_email_settings

AUTH_TOKEN_LIFETIME_SECONDS = 60 * 60 * 24 * 7  # 7 days


logger = logging.getLogger(__name__)


class UserManager(UUIDIDMixin, BaseUserManager[User, uuid.UUID]):
    reset_password_token_secret = get_auth_settings().token_secret
    verification_token_secret = get_auth_settings().token_secret

    async def on_after_register(self, user: User, request: Request | None = None):
        logger.info(f"User {user.id} has registered.")
        try:
            await self.request_verify(user, request)
        except Exception:
            logger.exception("Failed to start email verification for user %s", user.id)

    async def on_after_forgot_password(
        self, user: User, token: str, request: Request | None = None
    ):
        """Best-effort: a send failure must never fail the
        /forgot-password request, since that would leak whether the given
        email is registered (fastapi-users' router responds 202 either
        way). A failed send just means no email goes out for this
        request; the user can ask again."""
        reset_url = (
            f"{get_email_settings().frontend_url}/auth/reset-password?token={token}"
        )
        try:
            await send_email(
                to=user.email,
                subject="Reset your Keryx password",
                html=(
                    f'<p>Click <a href="{reset_url}">here</a> to reset your '
                    "Keryx password. This link expires in 1 hour.</p>"
                ),
            )
        except Exception:
            logger.exception("Failed to send password-reset email to user %s", user.id)

    async def on_after_request_verify(
        self, user: User, token: str, request: Request | None = None
    ):
        """Best-effort, same rationale as on_after_forgot_password: a send
        failure must never fail the request that triggered it (here,
        /auth/register or /auth/request-verify-token)."""
        verify_url = f"{get_email_settings().frontend_url}/auth/verify?token={token}"
        try:
            await send_email(
                to=user.email,
                subject="Verify your Keryx email",
                html=(
                    f'<p>Click <a href="{verify_url}">here</a> to verify '
                    "your Keryx account.</p>"
                ),
            )
        except Exception:
            logger.exception("Failed to send verification email to user %s", user.id)

    async def on_after_verify(self, user: User, request: Request | None = None):
        logger.info(f"User {user.id} has verified their email.")

    async def on_after_reset_password(self, user: User, request: Request | None = None):
        logger.info(f"User {user.id} has reset their password.")


async def get_user_manager(user_db: SQLAlchemyUserDatabase = Depends(get_user_db)):
    yield UserManager(user_db)


cookie_transport = CookieTransport(
    cookie_max_age=AUTH_TOKEN_LIFETIME_SECONDS,
    cookie_secure=get_auth_settings().cookie_secure,
)


def get_database_strategy(
    access_token_db: AccessTokenDatabase[AccessToken] = Depends(get_access_token_db),
) -> DatabaseStrategy:

    return DatabaseStrategy(
        access_token_db, lifetime_seconds=AUTH_TOKEN_LIFETIME_SECONDS
    )


auth_backend = AuthenticationBackend(
    name="cookie",
    transport=cookie_transport,
    get_strategy=get_database_strategy,
)

fastapi_users = FastAPIUsers[User, uuid.UUID](get_user_manager, [auth_backend])
