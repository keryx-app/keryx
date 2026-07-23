"""Seed the database with an initial admin user."""

import asyncio
import logging

from fastapi_users.exceptions import UserAlreadyExists
from fastapi_users_db_sqlalchemy import SQLAlchemyUserDatabase

from api.auth import UserManager
from api.database import SessionLocal
from api.routers.auth.schemas import UserCreate
from api.services.news import list_news_sources
from api.services.users import subscribe_to_news_sources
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
            user = await user_manager.create(
                UserCreate(email=ADMIN_EMAIL, password=ADMIN_PASSWORD)
            )
            logger.info("Created user: %s", ADMIN_EMAIL)
        except UserAlreadyExists:
            user = await user_db.get_by_email(ADMIN_EMAIL)
            logger.info("Skipping existing user: %s", ADMIN_EMAIL)

        news_sources = await list_news_sources(db)
        await subscribe_to_news_sources(
            user.id, [source.id for source in news_sources], db
        )
        logger.info(
            "Subscribed %s to %d news source(s)", ADMIN_EMAIL, len(news_sources)
        )


def main() -> None:
    asyncio.run(seed_user())


if __name__ == "__main__":
    main()
