from dataclasses import dataclass

from fastapi import Query

from api.auth import fastapi_users

get_current_user = fastapi_users.current_user(active=True)


@dataclass
class PaginationParams:
    limit: int = Query(20, ge=1, le=100)
    offset: int = Query(0, ge=0)
