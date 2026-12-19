"""Unit tests for `api.platform.errors` and the handler that maps them."""

import json

import pytest

from api.platform.errors import (
    BadRequestError,
    ConflictError,
    DomainError,
    InvalidInputError,
    NotFoundError,
    ServiceUnavailableError,
    TooManyRequestsError,
)


@pytest.mark.parametrize(
    ("error_type", "status_code"),
    [
        (BadRequestError, 400),
        (NotFoundError, 404),
        (ConflictError, 409),
        (InvalidInputError, 422),
        (TooManyRequestsError, 429),
        (ServiceUnavailableError, 503),
    ],
)
def test_each_base_carries_its_status_code(error_type, status_code):
    assert issubclass(error_type, DomainError)
    assert error_type.status_code == status_code


async def test_the_handler_sends_the_status_code_and_message_as_detail():
    from api.main import domain_error_handler

    class WidgetNotFoundError(NotFoundError):
        pass

    response = await domain_error_handler(None, WidgetNotFoundError("No widget: w1"))

    assert response.status_code == 404
    assert json.loads(response.body) == {"detail": "No widget: w1"}


async def test_the_handler_adds_the_errors_details():
    from api.main import domain_error_handler

    class SlowDown(TooManyRequestsError):
        def details(self):
            return {"resets_at": "2026-12-20T00:00:00+00:00"}

    response = await domain_error_handler(None, SlowDown("Wait"))

    assert response.status_code == 429
    assert json.loads(response.body) == {
        "detail": "Wait",
        "resets_at": "2026-12-20T00:00:00+00:00",
    }
