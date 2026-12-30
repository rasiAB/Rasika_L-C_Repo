import os
from pathlib import Path

from cargomatch.errors import InvalidSettingError, MissingSettingError, NotFoundError
from cargomatch.models import AdminAccount, DatabaseSettings, Location

PROJECT_DIR = Path(__file__).resolve().parent
ENV_FILE = PROJECT_DIR / ".env"

LOCATIONS = (
    Location("Pune", 18.5204, 73.8567),
    Location("Mumbai", 19.0760, 72.8777),
    Location("Mumbai Outskirts", 19.2180, 72.9780),
    Location("Mumbai Far", 19.4000, 73.1000),
    Location("Nashik", 19.9975, 73.7898),
    Location("Nagpur", 21.1458, 79.0882),
    Location("Kolhapur", 16.7050, 74.2433),
    Location("Chennai", 13.0827, 80.2707),
    Location("Chennai Outskirts", 12.9800, 80.1500),
    Location("Bengaluru", 12.9716, 77.5946),
)

BUFFER_MINUTES = 15
DETOUR_LIMIT_KM = 30
ROAD_FACTOR = 1.3
HOLD_MINUTES = 15
DRIVER_RESPONSE_MINUTES = 30
EXPIRY_ALERT_DAYS = 30
EARTH_RADIUS_KM = 6371
PEAK_SPEED_KMH = 25
NORMAL_SPEED_KMH = 40
PEAK_HOURS = (8, 9, 10, 11, 17, 18, 19, 20, 21)
BASE_FARE = 500
RATE_PER_KM = 25
RATE_PER_KG = 0.5
OUTSKIRTS_RATE_PER_KM = 15
VEHICLE_TYPE_RATE_PER_KM = {
    "open": 1,
    "closed": 3,
    "refrigerated": 8,
    "trailer": 6,
}
EXACT_TIME_SURCHARGE_PERCENT = 5
ALLOWED_VEHICLE_TYPES = {
    "general": ("open", "closed", "refrigerated", "trailer"),
    "fragile": ("closed", "refrigerated"),
    "perishable": ("refrigerated",),
    "hazardous": ("closed", "trailer"),
}

_REQUIRED_SETTINGS = (
    "DB_HOST",
    "DB_PORT",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
)

_ADMIN_SETTINGS = (
    "ADMIN_NAME",
    "ADMIN_PHONE",
    "ADMIN_PASSWORD",
)


def load_database_settings(env_file: Path = ENV_FILE) -> DatabaseSettings:
    file_values = read_env_file(env_file)
    values = {name: _read_setting(name, file_values) for name in _REQUIRED_SETTINGS}
    return DatabaseSettings(
        host=values["DB_HOST"],
        port=_parse_port(values["DB_PORT"]),
        name=values["DB_NAME"],
        user=values["DB_USER"],
        password=values["DB_PASSWORD"],
    )


def load_admin_account(env_file: Path = ENV_FILE) -> AdminAccount:
    file_values = read_env_file(env_file)
    values = {name: _read_setting(name, file_values) for name in _ADMIN_SETTINGS}
    return AdminAccount(
        name=values["ADMIN_NAME"],
        phone=values["ADMIN_PHONE"],
        password=values["ADMIN_PASSWORD"],
    )


def read_env_file(env_file: Path) -> dict[str, str]:
    if not env_file.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in env_file.read_text(encoding="utf-8-sig").splitlines():
        name, value = _parse_env_line(raw_line)
        if name:
            values[name] = value
    return values


def find_location(name: str) -> Location:
    needle = name.strip().casefold()
    for location in LOCATIONS:
        if location.name.casefold() == needle:
            return location
    raise NotFoundError("Location", name)


def _read_setting(name: str, file_values: dict[str, str]) -> str:
    environment_value = os.environ.get(name, "").strip()
    if environment_value:
        return environment_value
    file_value = file_values.get(name, "").strip()
    if file_value:
        return file_value
    raise MissingSettingError(name)


def _parse_env_line(raw_line: str) -> tuple[str, str]:
    line = raw_line.strip()
    if not line or line.startswith("#") or "=" not in line:
        return "", ""
    name, value = line.split("=", 1)
    return name.strip(), _unquote(value.strip())


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def _parse_port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as error:
        raise InvalidSettingError("DB_PORT", value) from error
    if port < 1 or port > 65535:
        raise InvalidSettingError("DB_PORT", value)
    return port
