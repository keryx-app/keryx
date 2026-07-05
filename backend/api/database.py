from collections.abc import AsyncGenerator

from sqlalchemy import NullPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from api.settings import get_settings

SQLALCHEMY_DATABASE_URL = get_settings().database_url


engine = create_async_engine(SQLALCHEMY_DATABASE_URL, poolclass=NullPool)

SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Function that injects the database session in requests
    """
    async with SessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
