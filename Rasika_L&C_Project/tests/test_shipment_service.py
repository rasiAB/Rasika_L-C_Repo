import unittest

from cargomatch.errors import ValidationError
from cargomatch.models.shipment import NewShipment
from cargomatch.services.shipment_service import ShipmentService
from tests.fakes import FakeShipmentRepository


def _details(**overrides: str) -> NewShipment:
    values = {
        "goods": "Cotton bales",
        "weight_kg": "2000",
        "handling_type": "general",
        "pickup_location": "Pune",
        "drop_location": "Mumbai",
        "pickup_window_start": "2026-12-23 09:00",
        "pickup_window_end": "2026-12-23 12:00",
    }
    values.update(overrides)
    return NewShipment(**values)


class ShipmentServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.shipments = FakeShipmentRepository()
        self.service = ShipmentService(self.shipments)

    def test_posts_shipment_with_valid_details(self) -> None:
        saved = self.service.post_shipment(1, _details())

        self.assertEqual(saved.goods, "Cotton bales")
        self.assertEqual(saved.pickup_location, "Pune")
        self.assertEqual(saved.drop_location, "Mumbai")
        self.assertEqual(len(self.service.list_shipments(1)), 1)

    def test_rejects_zero_weight(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.post_shipment(1, _details(weight_kg="0"))

    def test_rejects_window_end_before_start(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.post_shipment(
                1,
                _details(
                    pickup_window_start="2026-12-23 12:00",
                    pickup_window_end="2026-12-23 09:00",
                ),
            )

    def test_rejects_unknown_location(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.post_shipment(1, _details(pickup_location="Delhi"))


if __name__ == "__main__":
    unittest.main()
