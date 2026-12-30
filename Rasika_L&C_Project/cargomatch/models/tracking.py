from dataclasses import dataclass
from datetime import datetime


@dataclass
class TripEvent:
    id: int
    trip_id: int
    booking_id: int | None
    event_type: str
    detail: str
    created_at: datetime | None = None
