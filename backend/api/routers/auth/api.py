from fastapi import APIRouter

from api.auth import auth_backend, fastapi_users
from api.routers.auth.schemas import UserCreate, UserRead, UserUpdate

router = APIRouter(prefix="/auth")

router.include_router(
    fastapi_users.get_auth_router(auth_backend), tags=["Authentication"]
)

router.include_router(
    fastapi_users.get_register_router(UserRead, UserCreate),
    tags=["Authentication"],
)
router.include_router(
    fastapi_users.get_reset_password_router(),
    tags=["Authentication"],
)
router.include_router(
    fastapi_users.get_verify_router(UserRead),
    tags=["Authentication"],
)

router.include_router(
    fastapi_users.get_users_router(UserRead, UserUpdate),
    prefix="/users",
    tags=["Users"],
)
