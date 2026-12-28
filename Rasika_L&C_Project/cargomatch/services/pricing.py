from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal

from cargomatch.models.pricing import PriceBreakdown
from cargomatch.models.shipment import Shipment
from cargomatch.services.travel import distance_km
from config import (
    BASE_FARE,
    EXACT_TIME_SURCHARGE_PERCENT,
    OUTSKIRTS_RATE_PER_KM,
    RATE_PER_KG,
    RATE_PER_KM,
    ROAD_FACTOR,
    VEHICLE_TYPE_RATE_PER_KM,
)


def price_for(shipment: Shipment, vehicle_type: str, detour_km: Decimal) -> PriceBreakdown:
    straight_km = distance_km(shipment.pickup_location, shipment.drop_location)
    haul_km = _road_km(Decimal(str(straight_km)))
    return PriceBreakdown(
        base=_money(Decimal(str(BASE_FARE))),
        distance=_charge(haul_km, RATE_PER_KM),
        weight=_charge(shipment.weight_kg, RATE_PER_KG),
        vehicle_type=_charge(haul_km, VEHICLE_TYPE_RATE_PER_KM[vehicle_type]),
        outskirts=_charge(_road_km(detour_km), OUTSKIRTS_RATE_PER_KM),
    )


def with_exact_time_surcharge(price: PriceBreakdown) -> PriceBreakdown:
    surcharge = price.total * Decimal(str(EXACT_TIME_SURCHARGE_PERCENT)) / 100
    return replace(price, exact_time_surcharge=_money(surcharge))


def _road_km(straight_km: Decimal) -> Decimal:
    return straight_km * Decimal(str(ROAD_FACTOR))


def _charge(quantity: Decimal, rate: float) -> Decimal:
    return _money(quantity * Decimal(str(rate)))


def _money(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
