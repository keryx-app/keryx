"""Base classes for errors a domain raises when a request can't be served.

Each base carries the HTTP status it maps to, so routers don't catch domain
errors just to re-raise them: the handler in `api/main.py` turns any
`DomainError` into `{"detail": str(exc), **exc.details()}` with the error's
`status_code`.
A domain error subclasses the base that says what went wrong; it stays free
of HTTP types, so services raise it the same way from a request or an
Inngest step.
"""


class DomainError(Exception):
    """A request a domain refuses. Subclass one of the bases below rather
    than this one."""

    status_code = 400

    def details(self) -> dict[str, object]:
        """Fields the response body carries beside `detail`, as JSON values
        (a retry time, a limit). None by default."""
        return {}


class BadRequestError(DomainError):
    """The request names something invalid as a whole: unknown or duplicate
    ids in a list, a malformed token."""

    status_code = 400


class NotFoundError(DomainError):
    """The request names a single thing that doesn't exist."""

    status_code = 404


class ConflictError(DomainError):
    """The request clashes with the current state: a duplicate name, or a
    delete that would leave something orphaned."""

    status_code = 409


class InvalidInputError(DomainError):
    """The request's values are well-formed but don't make sense together:
    an end date before the start date, filters that exclude each other."""

    status_code = 422


class TooManyRequestsError(DomainError):
    """The caller has used up an allowance (a daily cap) and has to wait."""

    status_code = 429


class ServiceUnavailableError(DomainError):
    """A service the request depends on (an LLM, an external API) failed,
    and trying again later may work."""

    status_code = 503
