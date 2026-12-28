from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from cargomatch.models.pricing import STANDARD, PriceBreakdown
from cargomatch.models.shipment import Shipment

RESPONSE_PENDING = "pending"
RESPONSE_ACCEPTED = "accepted"
RESPONSE_REJECTED = "rejected"
RESPONSE_EXPIRED = "expired"


@dataclass
class Booking:
    id: int
    trip_id: int
    shipment_id: int
    status: str
    hold_expires_at: datetime
    pickup_otp: str
    delivery_otp: str
    estimated_cost: Decimal
    extra_distance_km: Decimal
    earliest_pickup: datetime
    pickup_option: str = STANDARD
    driver_response: str = RESPONSE_ACCEPTED
    response_due_at: datetime | None = None

    @property
    def awaiting_driver(self) -> bool:
        return self.status == "confirmed" and self.driver_response == RESPONSE_PENDING

    @property
    def accepted(self) -> bool:
        return self.driver_response == RESPONSE_ACCEPTED


@dataclass(frozen=True)
class Match:
    trip_id: int
    shipment_id: int
    vehicle_id: int
    driver_id: int
    registration_number: str
    earliest_pickup: datetime
    reach_time: datetime
    detour_km: Decimal
    extra_distance_km: Decimal
    estimated_cost: Decimal
    free_capacity_kg: Decimal
    utilisation: Decimal
    reasons: tuple[str, ...]
    vehicle_type: str
    driver_name: str
    unbuffered_reach_time: datetime
    price: PriceBreakdown


@dataclass(frozen=True)
class BookingOverview:
    booking: Booking
    shipment: Shipment
    registration_number: str
    vehicle_type: str
    driver_name: str


@dataclass(frozen=True)
class SharedContacts:
    shipper_name: str
    shipper_phone: str
    driver_name: str
    driver_phone: str
    registration_number: str
    goods: str
    weight_kg: Decimal
    pickup_location: str
    drop_location: str
    earliest_pickup: datetime
    pickup_option: str = STANDARD
