from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import NullPool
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
