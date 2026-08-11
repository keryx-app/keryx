"""Seed the database with an initial admin user."""

import asyncio
import logging

from fastapi_users.exceptions import UserAlreadyExists
from fastapi_users_db_sqlalchemy import SQLAlchemyUserDatabase
from sqlalchemy import delete

from api.auth import UserManager
from api.database import SessionLocal
from api.routers.auth.schemas import UserCreate

# Imported (but unused directly) so its Tag class is registered before
# SQLAlchemy resolves User.tags' string-based relationship() to "Tag".
from infrastructure.models import news  # noqa: F401
from infrastructure.models.user import User, selected_tags

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ADMIN_EMAIL = "admin@keryx.news"
ADMIN_PASSWORD = "123456"


async def seed_user() -> None:
    async with SessionLocal() as db:
        user_db = SQLAlchemyUserDatabase(db, User)
        user_manager = UserManager(user_db)

        try:
            user = await user_manager.create(
                UserCreate(email=ADMIN_EMAIL, password=ADMIN_PASSWORD)
            )
            logger.info("Created user: %s", ADMIN_EMAIL)
        except UserAlreadyExists:
            user = await user_manager.get_by_email(ADMIN_EMAIL)
            logger.info("Skipping existing user: %s", ADMIN_EMAIL)

        result = await db.execute(
            delete(selected_tags).where(selected_tags.c.user_id == user.id)
        )
        await db.commit()
        if result.rowcount:
            logger.info(
                "Cleared %d stale tag selection(s) for %s",
                result.rowcount,
                ADMIN_EMAIL,
            )


def main() -> None:
    asyncio.run(seed_user())


if __name__ == "__main__":
    main()
