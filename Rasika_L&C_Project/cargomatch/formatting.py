from datetime import datetime

from cargomatch.models.pricing import EXACT


def route_label(origin: str, destination: str) -> str:
    return f"{origin.strip()} to {destination.strip()}"


def moment_label(value: datetime) -> str:
    return value.astimezone().strftime("%Y-%m-%d %H:%M")


def pickup_option_label(option: str) -> str:
    return "Exact time" if option == EXACT else "Standard"
