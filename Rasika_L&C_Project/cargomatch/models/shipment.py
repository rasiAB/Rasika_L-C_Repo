from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

HANDLING_TYPES = (
    "general",
    "fragile",
    "perishable",
    "hazardous",
)


@dataclass
class Shipment:
    id: int
    shipper_id: int
    goods: str
    weight_kg: Decimal
    handling_type: str
    pickup_location: str
    drop_location: str
    pickup_window_start: datetime
    pickup_window_end: datetime
    status: str = "posted"


@dataclass(frozen=True)
class NewShipment:
    goods: str
    weight_kg: str
    handling_type: str
    pickup_location: str
    drop_location: str
    pickup_window_start: str
    pickup_window_end: str
