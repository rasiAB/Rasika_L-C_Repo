from dataclasses import dataclass
from datetime import datetime


@dataclass
class Trip:
    id: int
    provider_id: int
    vehicle_id: int
    driver_id: int
    origin: str
    drop_point: str
    arrival_time: datetime
    unload_minutes: int
    status: str = "posted"
    delay_minutes: int = 0


@dataclass(frozen=True)
class NewTrip:
    registration_number: str
    driver_phone: str
    origin: str
    drop_point: str
    arrival_time: str
    unload_minutes: str
