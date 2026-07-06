from fastapi_users_db_sqlalchemy import SQLAlchemyBaseUserTableUUID

from infrastructure.base import Base


class User(SQLAlchemyBaseUserTableUUID, Base):
    """Model representing an authenticated user."""

    __tablename__ = "users"
