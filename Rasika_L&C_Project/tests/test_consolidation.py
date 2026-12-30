import unittest
from datetime import date, datetime, timedelta

from cargomatch.models.fleet import (
    VEHICLE_DOCUMENT_TYPES,
    LicenceDetails,
    NewDriver,
    NewVehicle,
    VehicleDocumentDetails,
)
from cargomatch.models.shipment import NewShipment
from cargomatch.models.trip import NewTrip
from cargomatch.models.user import NewProvider, NewShipper
from cargomatch.services.auth_service import AuthService
from cargomatch.services.consolidation_service import ConsolidationService
from cargomatch.services.fleet_service import FleetService
from cargomatch.services.hold_service import HoldService
from cargomatch.services.matching_service import MatchingService
from cargomatch.services.shipment_service import ShipmentService
from cargomatch.services.trip_service import TripService
from cargomatch.services.verification_service import VerificationService
from tests.drivers import add_linked_driver, save_driver_licence
from tests.fakes import (
    FakeBookingRepository,
    FakeDocumentRepository,
    FakeFleetRepository,
    FakeShipmentRepository,
    FakeTripRepository,
    FakeUserRepository,
)

FUTURE = (date.today() + timedelta(days=365)).isoformat()
NOW = datetime(2026, 12, 28, 10, 0).astimezone()


class ConsolidationServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        users = FakeUserRepository()
        self.fleet_repo = FakeFleetRepository(users)
        self.documents = FakeDocumentRepository(self.fleet_repo)
        self.trips = FakeTripRepository()
        self.shipments = FakeShipmentRepository()
        self.bookings = FakeBookingRepository(self.shipments)
        auth = AuthService(users)
        self.fleet = FleetService(users, self.fleet_repo, self.documents)
        self.verification = VerificationService(self.documents)
        self.trip_service = TripService(self.fleet_repo, self.documents, self.trips)
        self.shipment_service = ShipmentService(self.shipments)
        holds = HoldService(self.bookings, self.shipments, lambda: NOW)
        matching = MatchingService(
            self.trips,
            self.shipments,
            self.fleet_repo,
            self.documents,
            self.bookings,
            holds,
        )
        self.consolidation = ConsolidationService(
            self.trips,
            self.shipments,
            self.fleet_repo,
            self.bookings,
            holds,
            matching,
        )
        shipper = auth.register_shipper(
            NewShipper("Asha", "Patil Traders", "9111111111", "secret1")
        )
        provider = auth.register_provider(
            NewProvider("Ravi", "Ravi Fleet", "9222222222", "secret1")
        )
        self.shipper_id = shipper.user_id
        self.provider_id = provider.user_id
        self.fleet.add_vehicle(
            self.provider_id,
            NewVehicle("MH12AB1234", "closed", "5000"),
        )
        add_linked_driver(
            self.fleet,
            self.provider_id,
            NewDriver("Suresh", "9444444444", "secret1"),
        )
        self._verify_all_papers()
        self.trip = self.trip_service.post_trip(
            self.provider_id,
            NewTrip(
                "MH12AB1234",
                "9444444444",
                "Pune",
                "Mumbai",
                "2026-12-28 12:00",
                "30",
            ),
        )

    def test_combines_compatible_shipments_on_one_trip(self) -> None:
        first = self._post_shipment()
        second = self._post_shipment(goods="Steel rods")

        plan = self.consolidation.consolidate(self.trip.id)

        self.assertEqual(plan.shipment_ids, (first.id, second.id))
        self.assertEqual(plan.total_weight_kg, 4000)
        self.assertIn("same drop location", plan.reasons)

    def test_skips_shipment_that_would_overload_the_vehicle(self) -> None:
        first = self._post_shipment()
        second = self._post_shipment(goods="Steel rods")
        self._post_shipment(goods="Paper rolls")

        plan = self.consolidation.consolidate(self.trip.id)

        self.assertEqual(plan.shipment_ids, (first.id, second.id))

    def test_does_not_combine_shipments_with_different_drops(self) -> None:
        first = self._post_shipment(drop_location="Pune")
        self._post_shipment(drop_location="Nashik")

        plan = self.consolidation.consolidate(self.trip.id)

        self.assertEqual(plan.shipment_ids, (first.id,))

    def test_skips_later_pickup_that_misses_its_window(self) -> None:
        first = self._post_shipment(
            pickup_location="Mumbai",
            pickup_window_start="2026-12-28 13:00",
            pickup_window_end="2026-12-28 18:00",
        )
        self._post_shipment(
            goods="Cloth",
            pickup_location="Mumbai Outskirts",
            pickup_window_start="2026-12-28 13:00",
            pickup_window_end="2026-12-28 13:10",
        )

        plan = self.consolidation.consolidate(self.trip.id)

        self.assertEqual(plan.shipment_ids, (first.id,))

    def _post_shipment(self, **overrides: str):
        values = {
            "goods": "Cotton bales",
            "weight_kg": "2000",
            "handling_type": "general",
            "pickup_location": "Mumbai",
            "drop_location": "Pune",
            "pickup_window_start": "2026-12-28 13:00",
            "pickup_window_end": "2026-12-28 18:00",
        }
        values.update(overrides)
        return self.shipment_service.post_shipment(self.shipper_id, NewShipment(**values))

    def _verify_all_papers(self) -> None:
        for document_type in VEHICLE_DOCUMENT_TYPES:
            self.fleet.save_vehicle_document(
                self.provider_id,
                VehicleDocumentDetails(
                    "MH12AB1234",
                    document_type,
                    f"{document_type}-1",
                    FUTURE,
                ),
            )
        save_driver_licence(
            self.fleet,
            "9444444444",
            LicenceDetails("MH1420110012345", "HMV", FUTURE),
        )
        vehicle = self.fleet_repo.find_vehicle_by_registration("MH12AB1234")
        for document in self.documents.list_vehicle_documents(vehicle.id):
            self.verification.verify_vehicle_document(document.id)
        licence = self.documents.find_licence_by_driver(
            self.fleet_repo.find_driver_by_phone("9444444444").user_id
        )
        self.verification.verify_licence(licence.id)


if __name__ == "__main__":
    unittest.main()
