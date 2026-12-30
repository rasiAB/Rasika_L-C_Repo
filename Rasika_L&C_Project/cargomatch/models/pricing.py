from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

STANDARD = "standard"
EXACT = "exact"
PICKUP_OPTIONS = (STANDARD, EXACT)


@dataclass(frozen=True)
class PriceBreakdown:
    base: Decimal
    distance: Decimal
    weight: Decimal
    vehicle_type: Decimal
    outskirts: Decimal
    exact_time_surcharge: Decimal = Decimal("0.00")

    @property
    def total(self) -> Decimal:
        return (
            self.base
            + self.distance
            + self.weight
            + self.vehicle_type
            + self.outskirts
            + self.exact_time_surcharge
        )


@dataclass(frozen=True)
class PickupOption:
    kind: str
    pickup_time: datetime
    price: PriceBreakdown


@dataclass(frozen=True)
class PickupChoices:
    standard: PickupOption
    exact: PickupOption | None = None
    exact_note: str = ""


@dataclass(frozen=True)
class PickupRequest:
    kind: str = STANDARD
    exact_time: str = ""
