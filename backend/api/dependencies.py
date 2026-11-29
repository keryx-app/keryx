import secrets
import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Query
from fastapi.security import APIKeyHeader
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth import fastapi_users
from api.platform.database import get_async_session
from api.platform.settings import get_admin_settings
from infrastructure.models.user import User

get_current_user = fastapi_users.current_user(active=True)

# Used by verify_admin_access below: returns None instead of raising when
# there's no cookie session, an inactive user, or the token is invalid --
# `optional=True` suppresses every exception _authenticate() would otherwise
# raise, so the caller can fall back to checking the API key.
get_current_user_optional = fastapi_users.current_user(active=True, optional=True)


async def get_current_user_id_for_stream(
    user: User = Depends(get_current_user),
    auth_session: AsyncSession = Depends(get_async_session),
) -> uuid.UUID:
    """`get_current_user` for long-lived streaming (SSE) routes: same 401s,
    but returns only the user's id and hands the DB connection back first.

    fastapi-users looks the cookie's token up through `get_async_session`.
    That generator is request-scoped, so it would only close after the
    stream ends, keeping a pooled connection idle in a transaction for as
    long as the client listens. `Depends(..., scope="function")` doesn't help:
    the scope isn't inherited by sub-dependencies. FastAPI caches
    `get_async_session` per request, so `auth_session` is the very session
    the auth lookup used, and closing it here returns its connection to the
    pool before the response starts streaming."""
    user_id = user.id
    await auth_session.close()
    return user_id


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
