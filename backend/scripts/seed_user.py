"""Seed the database with an admin superuser account and a regular test
account, both used by e2e tests and local dev."""

import asyncio
import logging

from fastapi_users.exceptions import UserAlreadyExists
from fastapi_users_db_sqlalchemy import SQLAlchemyUserDatabase
from sqlalchemy import delete, update

from api.auth import UserManager
from api.database import SessionLocal
from api.routers.auth.schemas import UserCreate, UserUpdate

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


async def _get_or_create_user(
    user_manager: UserManager, email: str, password: str, is_superuser: bool
) -> User:
    try:
        user = await user_manager.create(
            UserCreate(email=email, password=password, is_superuser=is_superuser)
        )
        logger.info("Created user: %s", email)
        return user
    except UserAlreadyExists:
        user = await user_manager.get_by_email(email)
        logger.info("Skipping existing user: %s", email)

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

        await _get_or_create_user(
            user_manager, SUPERUSER_EMAIL, SUPERUSER_PASSWORD, is_superuser=True
        )
        test_user = await _get_or_create_user(
            user_manager, TEST_USER_EMAIL, TEST_USER_PASSWORD, is_superuser=False
        )

        # These accounts predate topic-onboarding and email verification;
        # mark them done/verified so e2e specs that log in as them land
        # straight on /news instead of /onboarding/topics or
        # /auth/verify-email.
        await db.execute(
            update(User)
            .where(User.email.in_([SUPERUSER_EMAIL, TEST_USER_EMAIL]))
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
