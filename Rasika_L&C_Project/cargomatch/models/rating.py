from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass
class Rating:
    id: int
    booking_id: int
    rater_id: int
    ratee_id: int
    score: int
    created_at: datetime | None = None


@dataclass(frozen=True)
class ProviderPerformance:
    provider_id: int
    average_rating: Decimal
    completed_trips: int
    rating_count: int
