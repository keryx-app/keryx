import secrets
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Query
from fastapi.security import APIKeyHeader

from api.auth import fastapi_users
from api.settings import get_admin_settings

get_current_user = fastapi_users.current_user(active=True)

_admin_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def verify_admin_api_key(
    api_key: str | None = Depends(_admin_api_key_header),
) -> None:
    settings = get_admin_settings()
    if api_key is None or not secrets.compare_digest(api_key, settings.admin_api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


@dataclass
class PaginationParams:
    limit: int = Query(20, ge=1, le=100)
    offset: int = Query(0, ge=0)
