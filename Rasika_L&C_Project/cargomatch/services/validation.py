from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from cargomatch.errors import ValidationError
from config import find_location

_PHONE_LENGTH = 10
_MIN_PASSWORD_LENGTH = 6


def require_text(value: str, field: str) -> str:
    text = value.strip()
    if not text:
        raise ValidationError(f"{field} is required")
    return text


def require_phone(phone: str) -> str:
    text = require_text(phone, "Phone")
    if not text.isdigit() or len(text) != _PHONE_LENGTH:
        raise ValidationError("Phone must be 10 digits")
    return text


def require_password(password: str) -> str:
    if len(password) < _MIN_PASSWORD_LENGTH:
        raise ValidationError("Password must be at least 6 characters")
    return password


def require_positive_number(value: str, field: str) -> Decimal:
    try:
        number = Decimal(value.strip())
    except (InvalidOperation, AttributeError) as error:
        raise ValidationError(f"{field} must be a number") from error
    if number <= 0:
        raise ValidationError(f"{field} must be above zero")
    return number


def require_whole_number(value: str, field: str) -> int:
    text = require_text(value, field)
    if not text.isdigit():
        raise ValidationError(f"{field} must be a whole number")
    return int(text)


def require_date(value: str, field: str) -> date:
    try:
        return date.fromisoformat(require_text(value, field))
    except ValueError as error:
        raise ValidationError(f"{field} must use YYYY-MM-DD") from error


def require_datetime(value: str, field: str) -> datetime:
    try:
        parsed = datetime.strptime(require_text(value, field), "%Y-%m-%d %H:%M")
    except ValueError as error:
        raise ValidationError(f"{field} must use YYYY-MM-DD HH:MM") from error
    return parsed.astimezone()


def require_location(name: str, field: str) -> str:
    location = find_location(require_text(name, field))
    return location.name


def require_choice(value: str, field: str, choices: tuple[str, ...]) -> str:
    text = require_text(value, field).casefold()
    for choice in choices:
        if choice.casefold() == text:
            return choice
    allowed = ", ".join(choices)
    raise ValidationError(f"{field} must be one of: {allowed}")
