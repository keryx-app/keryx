from fastapi import APIRouter

from api.auth import auth_backend, fastapi_users
from api.routers.auth.schemas import UserCreate, UserRead, UserUpdate

router = APIRouter(prefix="/auth")


def _set_operation_ids(
    sub_router: APIRouter, operation_ids: dict[tuple[str, str], str]
) -> APIRouter:
    """fastapi_users builds its routers internally, so we can't pass
    operation_id= to a decorator we own; patch the generated routes instead."""
    for route in sub_router.routes:
        for method in route.methods:
            operation_id = operation_ids.get((method, route.path))
            if operation_id:
                route.operation_id = operation_id
    return sub_router


router.include_router(
    _set_operation_ids(
        fastapi_users.get_auth_router(auth_backend),
        {
            ("POST", "/login"): "login",
            ("POST", "/logout"): "logout",
        },
    ),
    tags=["Authentication"],
)

router.include_router(
    _set_operation_ids(
        fastapi_users.get_register_router(UserRead, UserCreate),
        {("POST", "/register"): "register"},
    ),
    tags=["Authentication"],
)
router.include_router(
    _set_operation_ids(
        fastapi_users.get_reset_password_router(),
        {
            ("POST", "/forgot-password"): "forgotPassword",
            ("POST", "/reset-password"): "resetPassword",
        },
    ),
    tags=["Authentication"],
)
router.include_router(
    _set_operation_ids(
        fastapi_users.get_verify_router(UserRead),
        {
            ("POST", "/request-verify-token"): "requestVerifyToken",
            ("POST", "/verify"): "verifyUser",
        },
    ),
    tags=["Authentication"],
)

router.include_router(
    _set_operation_ids(
        fastapi_users.get_users_router(UserRead, UserUpdate),
        {
            ("GET", "/me"): "getCurrentUser",
            ("PATCH", "/me"): "updateCurrentUser",
            ("GET", "/{id}"): "getUser",
            ("PATCH", "/{id}"): "updateUser",
            ("DELETE", "/{id}"): "deleteUser",
        },
    ),
    prefix="/users",
    tags=["Users"],
)
