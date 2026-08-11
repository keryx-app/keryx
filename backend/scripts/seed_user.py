"""Seed the database with an initial admin user."""

import asyncio
import logging

from fastapi_users.exceptions import UserAlreadyExists
from fastapi_users_db_sqlalchemy import SQLAlchemyUserDatabase

from api.auth import UserManager
from api.database import SessionLocal
from api.routers.auth.schemas import UserCreate
from infrastructure.models.user import User

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ADMIN_EMAIL = "admin@keryx.news"
ADMIN_PASSWORD = "123456"


async def seed_user() -> None:
    async with SessionLocal() as db:
        user_db = SQLAlchemyUserDatabase(db, User)
        user_manager = UserManager(user_db)

        try:
            await user_manager.create(
                UserCreate(email=ADMIN_EMAIL, password=ADMIN_PASSWORD)
            )
            logger.info("Created user: %s", ADMIN_EMAIL)
        except UserAlreadyExists:
            logger.info("Skipping existing user: %s", ADMIN_EMAIL)


def main() -> None:
    asyncio.run(seed_user())


if __name__ == "__main__":
    main()
