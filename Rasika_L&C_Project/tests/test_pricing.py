import unittest
from datetime import datetime
from decimal import Decimal

from cargomatch.models.fleet import VEHICLE_TYPES
from cargomatch.models.shipment import Shipment
from cargomatch.services.pricing import price_for, with_exact_time_surcharge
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


def _shipment(weight: str = "2000", drop: str = "Pune") -> Shipment:
    start = datetime(2026, 12, 28, 13, 0).astimezone()
    return Shipment(1, 1, "Cotton", Decimal(weight), "general", "Mumbai", drop, start, start)


def _road_km(origin: str, destination: str) -> Decimal:
    return Decimal(str(distance_km(origin, destination))) * Decimal(str(ROAD_FACTOR))


class PricingTest(unittest.TestCase):
    def test_each_part_uses_its_configured_rate(self) -> None:
        price = price_for(_shipment(), "closed", Decimal("10"))
        road = _road_km("Mumbai", "Pune")
        detour = Decimal("10") * Decimal(str(ROAD_FACTOR))

        self.assertEqual(price.base, Decimal(BASE_FARE))
        self.assertAlmostEqual(price.distance, road * RATE_PER_KM, delta=Decimal("0.01"))
        self.assertEqual(price.weight, Decimal("2000") * Decimal(str(RATE_PER_KG)))
        self.assertAlmostEqual(
            price.vehicle_type,
            road * VEHICLE_TYPE_RATE_PER_KM["closed"],
            delta=Decimal("0.01"),
        )
        self.assertEqual(price.outskirts, detour * OUTSKIRTS_RATE_PER_KM)
        self.assertEqual(price.exact_time_surcharge, Decimal("0"))

    def test_total_is_the_sum_of_the_parts(self) -> None:
        price = price_for(_shipment(), "trailer", Decimal("7.5"))

        parts = (price.base, price.distance, price.weight, price.vehicle_type, price.outskirts)
        self.assertEqual(price.total, sum(parts))

    def test_every_vehicle_type_has_a_rate(self) -> None:
        self.assertEqual(set(VEHICLE_TYPE_RATE_PER_KM), set(VEHICLE_TYPES))

    def test_refrigerated_costs_more_than_open(self) -> None:
        cheap = price_for(_shipment(), "open", Decimal("0"))
        costly = price_for(_shipment(), "refrigerated", Decimal("0"))

        self.assertGreater(costly.vehicle_type, cheap.vehicle_type)
        self.assertEqual(costly.distance, cheap.distance)

    def test_heavier_and_longer_loads_cost_more(self) -> None:
        base = price_for(_shipment("1000"), "closed", Decimal("0"))
        heavier = price_for(_shipment("3000"), "closed", Decimal("0"))
        longer = price_for(_shipment("1000", "Nagpur"), "closed", Decimal("0"))

        self.assertGreater(heavier.weight, base.weight)
        self.assertGreater(longer.distance, base.distance)

    def test_exact_time_adds_the_configured_surcharge(self) -> None:
        price = price_for(_shipment(), "closed", Decimal("0"))

        exact = with_exact_time_surcharge(price)

        expected = price.total * Decimal(EXACT_TIME_SURCHARGE_PERCENT) / 100
        self.assertEqual(EXACT_TIME_SURCHARGE_PERCENT, 5)
        self.assertAlmostEqual(exact.exact_time_surcharge, expected, delta=Decimal("0.01"))
        self.assertEqual(exact.total, price.total + exact.exact_time_surcharge)


if __name__ == "__main__":
    unittest.main()
