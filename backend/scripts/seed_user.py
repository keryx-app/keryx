"""Seed the database with an admin superuser account, a regular test
account, and a set of per-(spec x browser-project) e2e fixture accounts --
all used by e2e tests and local dev."""

import asyncio
import logging

from fastapi_users.exceptions import UserNotExists
from fastapi_users_db_sqlalchemy import SQLAlchemyUserDatabase
from sqlalchemy import delete, update

from api.auth import UserManager
from api.domains.users.service.subscriptions import register_free_subscription
from api.platform.database import SessionLocal
from api.routers.auth.schemas import UserUpdate

# Imported (but unused directly) so the `tags` table (defined by the `Tag`
# model) is registered in Base.metadata before `selected_tags`'s foreign key
# to it is resolved.
from infrastructure.models import news  # noqa: F401
from infrastructure.models.user import User, selected_tags

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SUPERUSER_EMAIL = "admin@keryx.news"
SUPERUSER_PASSWORD = "123456"
TEST_USER_EMAIL = "test@keryx.news"
TEST_USER_PASSWORD = "123456"

# e2e specs that mutate persistent per-user state (bookmarks, tag
# preferences) register their own account rather than sharing
# TEST_USER_EMAIL, so that chromium/firefox/webkit -- which `just e2e` runs
# as concurrent Playwright projects against this same database -- don't
# race each other's writes to the same rows. Seeding one already-verified,
# already-onboarded account per (spec x project) combo up front lets those
# specs log straight in instead of each driving a real signup +
# verification round trip, while keeping that per-project isolation.
E2E_FIXTURE_PASSWORD = "super-secret-1"
E2E_FIXTURE_SLUGS = [
    "news-bookmarks",
    "news-voting",
    "news-groups",
    "news-topics",
    "news-paywall",
    "settings-regions",
    "settings-entities",
    "settings-feed",
    "breaking-news",
    "news-entity-chips",
    "newsletter",
    "top-stories",
    "story-page",
    "story-bookmarks",
    "story-share",
    "story-chat",
]
E2E_FIXTURE_PROJECTS = ["chromium", "firefox", "webkit"]
E2E_FIXTURE_EMAILS = [
    f"e2e-{slug}-{project}@keryx.news"
    for slug in E2E_FIXTURE_SLUGS
    for project in E2E_FIXTURE_PROJECTS
]


async def _get_or_create_user(
    user_manager: UserManager, email: str, password: str, is_superuser: bool
) -> User:
    """Creates the user by writing directly through `user_manager.user_db`,
    deliberately bypassing `UserManager.create()` -- which unconditionally
    fires `on_after_register` -> `request_verify` (api/auth.py), sending a
    real verification email through Resend for every account created.
    These seeded accounts are marked verified by this script in the same
    run (see the UPDATE below) and never go through a real inbox, so that
    email is pure waste -- and since `e2e-db-reset` fully drops and
    recreates the database, every seed run after a reset re-creates every
    account from scratch, multiplying the real sends further and burning
    through Resend's daily quota for no reason.
    """
    try:
        user = await user_manager.get_by_email(email)
        logger.info("Skipping existing user: %s", email)
    except UserNotExists:
        user = await user_manager.user_db.create(
            {
                "email": email,
                "hashed_password": user_manager.password_helper.hash(password),
                "is_active": True,
                "is_superuser": is_superuser,
                "is_verified": False,
            }
        )
        logger.info("Created user: %s", email)
        return user

    # A pre-existing row (e.g. admin@keryx.news, seeded as non-superuser
    # before this account was repurposed) needs its is_superuser flag
    # brought in line with what this run expects -- creation only runs the
    # first time, so this is the only path that can fix a stale value.
    if user.is_superuser != is_superuser:
        user = await user_manager.update(UserUpdate(is_superuser=is_superuser), user)
        logger.info("Set is_superuser=%s for %s", is_superuser, email)

    return user


async def seed_user() -> None:
    async with SessionLocal() as db:
        user_db = SQLAlchemyUserDatabase(db, User)
        user_manager = UserManager(user_db)

        superuser = await _get_or_create_user(
            user_manager, SUPERUSER_EMAIL, SUPERUSER_PASSWORD, is_superuser=True
        )
        test_user = await _get_or_create_user(
            user_manager, TEST_USER_EMAIL, TEST_USER_PASSWORD, is_superuser=False
        )
        fixture_users = [
            await _get_or_create_user(
                user_manager, email, E2E_FIXTURE_PASSWORD, is_superuser=False
            )
            for email in E2E_FIXTURE_EMAILS
        ]

        # _get_or_create_user bypasses on_after_register (see its
        # docstring), which is where real signups get their subscription.
        # Idempotent, so re-seeding leaves existing rows alone.
        for user in [superuser, test_user, *fixture_users]:
            await register_free_subscription(user.id, db)

        # These accounts predate topic-onboarding and email verification (or,
        # for the E2E_FIXTURE_EMAILS accounts, are seeded pre-verified by
        # design -- see the comment above); mark them done/verified so e2e
        # specs that log in as them land straight on /news instead of
        # /onboarding/topics or /auth/verify-email.
        await db.execute(
            update(User)
            .where(
                User.email.in_([SUPERUSER_EMAIL, TEST_USER_EMAIL, *E2E_FIXTURE_EMAILS])
            )
            .values(has_completed_onboarding=True, is_verified=True)
        )
        await db.commit()

        result = await db.execute(
            delete(selected_tags).where(selected_tags.c.user_id == test_user.id)
        )
        await db.commit()
        if result.rowcount:
            logger.info(
                "Reset %d stored tag preference(s) for %s",
                result.rowcount,
                TEST_USER_EMAIL,
            )


def main() -> None:
    asyncio.run(seed_user())


if __name__ == "__main__":
    main()
