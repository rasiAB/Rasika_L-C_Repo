from http import HTTPStatus

from cargomatch.errors import (
    AuthenticationError,
    CargoMatchError,
    DatabaseError,
    DuplicateError,
    EligibilityError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)


class SignInRequired(CargoMatchError):
    def __init__(self) -> None:
        super().__init__("Please log in")


class UnknownRoute(CargoMatchError):
    def __init__(self) -> None:
        super().__init__("Unknown request")


_STATUS_BY_ERROR = (
    (SignInRequired, HTTPStatus.UNAUTHORIZED),
    (AuthenticationError, HTTPStatus.UNAUTHORIZED),
    (ForbiddenError, HTTPStatus.FORBIDDEN),
    (NotFoundError, HTTPStatus.NOT_FOUND),
    (UnknownRoute, HTTPStatus.NOT_FOUND),
    (ValidationError, HTTPStatus.BAD_REQUEST),
    (DuplicateError, HTTPStatus.CONFLICT),
    (EligibilityError, HTTPStatus.CONFLICT),
    (DatabaseError, HTTPStatus.INTERNAL_SERVER_ERROR),
)


def status_for(error: CargoMatchError) -> HTTPStatus:
    for error_type, status in _STATUS_BY_ERROR:
        if isinstance(error, error_type):
            return status
    return HTTPStatus.BAD_REQUEST
