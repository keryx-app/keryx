import logging
import uuid

from fastapi import Depends, Request, Response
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

from api.domains.newsletters.service.admin_notifications import (
    notify_admin_of_new_account,
)
from api.domains.newsletters.service.email_templates import (
    render_password_reset_email,
    render_verification_email,
)
from api.domains.ranking.service.feed import request_login_refresh
from api.domains.users.service.subscriptions import register_free_subscription
from api.platform.database import AccessToken, User, get_access_token_db, get_user_db
from api.platform.email import get_email_sender
from api.platform.settings import get_auth_settings, get_email_settings

AUTH_TOKEN_LIFETIME_SECONDS = 60 * 60 * 24 * 7  # 7 days


logger = logging.getLogger(__name__)


class UserManager(UUIDIDMixin, BaseUserManager[User, uuid.UUID]):
    reset_password_token_secret = get_auth_settings().token_secret
    verification_token_secret = get_auth_settings().token_secret

    async def on_after_register(self, user: User, request: Request | None = None):
        logger.info(f"User {user.id} has registered.")
        # Not best-effort like the verification email below: a user
        # without a subscription can't be checked against plan limits
        # (KER-162), so a failure here should surface as an error.
        await register_free_subscription(user.id, self.user_db.session)
        try:
            await self.request_verify(user, request)
        except Exception:
            logger.exception("Failed to start email verification for user %s", user.id)
        # Best-effort too: the admin missing a notice must never fail signup.
        try:
            await notify_admin_of_new_account(user.id, user.email)
        except Exception:
            logger.exception("Failed to notify the admin of new user %s", user.id)

    async def on_after_login(
        self,
        user: User,
        request: Request | None = None,
        response: Response | None = None,
    ):
        # The ingest-time feed rebuild skips users who haven't logged in
        # recently (`select_active_user_ids`), so a returning user's feed is
        # refreshed here instead. Best-effort: never blocks the login.
        await request_login_refresh(user.id)

    async def on_after_forgot_password(
        self, user: User, token: str, request: Request | None = None
    ):
        """Best-effort: a send failure must never fail the
        /forgot-password request, since that would leak whether the given
        email is registered (fastapi-users' router responds 202 either
        way). A failed send just means no email goes out for this
        request; the user can ask again."""
        frontend_url = get_email_settings().frontend_url
        try:
            email = render_password_reset_email(
                to=user.email,
                reset_url=f"{frontend_url}/auth/reset-password?token={token}",
            )
            await get_email_sender().send(
                to=user.email,
                subject=email.subject,
                html=email.html,
                text=email.text,
                inline_images=email.inline_images,
            )
        except Exception:
            logger.exception("Failed to send password-reset email to user %s", user.id)

    async def on_after_request_verify(
        self, user: User, token: str, request: Request | None = None
    ):
        """Best-effort, same rationale as on_after_forgot_password: a send
        failure must never fail the request that triggered it (here,
        /auth/register or /auth/request-verify-token)."""
        frontend_url = get_email_settings().frontend_url
        try:
            email = render_verification_email(
                to=user.email,
                verify_url=f"{frontend_url}/auth/verify?token={token}",
            )
            await get_email_sender().send(
                to=user.email,
                subject=email.subject,
                html=email.html,
                text=email.text,
                inline_images=email.inline_images,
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
