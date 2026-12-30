class CargoMatchError(Exception):
    pass


class MissingSettingError(CargoMatchError):
    def __init__(self, setting_name: str) -> None:
        super().__init__(f"Missing setting: {setting_name}")
        self.setting_name = setting_name


class InvalidSettingError(CargoMatchError):
    def __init__(self, setting_name: str, value: str) -> None:
        super().__init__(f"Invalid value for {setting_name}: {value}")
        self.setting_name = setting_name
        self.value = value


class NotFoundError(CargoMatchError):
    def __init__(self, item: str, name: str) -> None:
        super().__init__(f"{item} not found: {name}")
        self.item = item
        self.name = name


class ValidationError(CargoMatchError):
    def __init__(self, message: str) -> None:
        super().__init__(message)


class DuplicateError(CargoMatchError):
    def __init__(self, field: str, value: str) -> None:
        super().__init__(f"{field} already in use: {value}")
        self.field = field
        self.value = value


class AuthenticationError(CargoMatchError):
    def __init__(self) -> None:
        super().__init__("Phone or password is incorrect")


class ForbiddenError(CargoMatchError):
    def __init__(self, message: str) -> None:
        super().__init__(message)


class EligibilityError(CargoMatchError):
    def __init__(self, message: str) -> None:
        super().__init__(message)


class DatabaseError(CargoMatchError):
    def __init__(self, message: str) -> None:
        super().__init__(message)


class FormCancelled(CargoMatchError):
    def __init__(self) -> None:
        super().__init__("Cancelled")
