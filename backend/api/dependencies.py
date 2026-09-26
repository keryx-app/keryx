import secrets
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Query
from fastapi.security import APIKeyHeader

from api.auth import fastapi_users
from api.settings import get_admin_settings
from infrastructure.models.user import User

get_current_user = fastapi_users.current_user(active=True)

# Used by verify_admin_access below: returns None instead of raising when
# there's no cookie session, an inactive user, or the token is invalid --
# `optional=True` suppresses every exception _authenticate() would otherwise
# raise, so the caller can fall back to checking the API key.
get_current_user_optional = fastapi_users.current_user(active=True, optional=True)

_admin_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def verify_admin_access(
    api_key: str | None = Depends(_admin_api_key_header),
    user: User | None = Depends(get_current_user_optional),
) -> None:
    """Gate for every `/admin/*` route (see api/routers/admin/api.py).

    Accepts either of two credentials:
    - The static `X-API-Key` header (used by the cron-ingest service, which
      has no user session).
    - A cookie session for a logged-in, active, superuser account.

    401 means no valid credential of either kind was presented at all; 403
    means a cookie session *was* presented and identifies a real, active
    user, but that user isn't a superuser.
    """
    settings = get_admin_settings()
    if api_key is not None and secrets.compare_digest(api_key, settings.admin_api_key):
        return
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    if not user.is_superuser:
        raise HTTPException(status_code=403, detail="Superuser privileges required")


async def verify_test_api_key(
    api_key: str | None = Depends(_admin_api_key_header),
) -> None:
    """Gate for every `/testing/*` route (see api/routers/testing/api.py).

    Unlike `verify_admin_access`, this accepts only the static `X-API-Key`
    header -- there's no notion of a superuser session for test-only
    scaffolding. The route this guards is also only mounted at all when
    `AppSettings.enable_test_endpoints` is true (api/main.py), so it's
    unreachable in any environment twice over."""
    settings = get_admin_settings()
    if api_key is None or not secrets.compare_digest(api_key, settings.admin_api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


@dataclass
class PaginationParams:
    limit: int = Query(20, ge=1, le=100)
    offset: int = Query(0, ge=0)
