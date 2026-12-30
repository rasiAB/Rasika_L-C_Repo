from dataclasses import dataclass

from cargomatch.errors import ValidationError
from cargomatch.services.validation import require_whole_number

_MAX_ID = 2_147_483_647


@dataclass(frozen=True)
class Fields:
    values: dict

    def text(self, name: str) -> str:
        value = self.values.get(name, "")
        if value is None:
            return ""
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise ValidationError(f"{_label(name)} is invalid")
        return str(value)

    def moment(self, name: str) -> str:
        value = self.text(name).strip().replace("T", " ")
        if len(value) == 19 and value.endswith(":00"):
            return value[:16]
        return value

    def number(self, name: str) -> int:
        value = self.text(name).strip()
        if not value.isascii() or len(value) > 10:
            raise ValidationError(f"{_label(name)} must be a whole number")
        number = require_whole_number(value, _label(name))
        if number > _MAX_ID:
            raise ValidationError(f"{_label(name)} is too large")
        return number


def _label(name: str) -> str:
    return name.replace("_", " ").capitalize()
