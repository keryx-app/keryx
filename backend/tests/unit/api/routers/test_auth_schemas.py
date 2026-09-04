"""The frontend RequireAuth onboarding gate reads `has_completed_onboarding`
off `GET /auth/users/me`, which serialises via `UserRead`; this pins that the
field stays on the schema."""

from api.routers.auth.schemas import UserRead


def test_user_read_exposes_has_completed_onboarding():
    field = UserRead.model_fields.get("has_completed_onboarding")
    assert field is not None
    assert field.annotation is bool
