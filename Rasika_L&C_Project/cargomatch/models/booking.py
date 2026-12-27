from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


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
