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


class RankingTest(unittest.TestCase):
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
        self.matching = MatchingService(
            self.trips,
            self.shipments,
            self.fleet_repo,
            self.documents,
            self.bookings,
            holds,
        )
        shipper = auth.register_shipper(
            NewShipper("Asha", "Patil Traders", "9111111111", "secret1")
        )
        provider = auth.register_provider(
            NewProvider("Ravi", "Ravi Fleet", "9222222222", "secret1")
        )
        self.shipper_id = shipper.user_id
        self.provider_id = provider.user_id
        self._add_ready_pair("MH12AB1234", "closed", "5000", "9444444444", "MH1420110012345")
        self._add_ready_pair("MH12CD5678", "closed", "10000", "9555555555", "MH1420110019999")

    def test_ranks_lower_cost_first(self) -> None:
        self._post_trip("MH12AB1234", "9444444444", "Mumbai", "2026-12-28 12:00")
        self._post_trip("MH12CD5678", "9555555555", "Mumbai Outskirts", "2026-12-28 11:00")
        shipment = self._post_shipment()

        matches = self.matching.matches_for_shipment(shipment.id)

        self.assertEqual(matches[0].registration_number, "MH12AB1234")
        self.assertLess(matches[0].estimated_cost, matches[1].estimated_cost)
        self.assertIn("rank 1", matches[0].reasons)

    def test_ranks_earlier_pickup_first_when_cost_is_equal(self) -> None:
        self._post_trip("MH12AB1234", "9444444444", "Mumbai", "2026-12-28 12:00")
        self._post_trip("MH12CD5678", "9555555555", "Mumbai", "2026-12-28 11:00")
        shipment = self._post_shipment(pickup_window_start="2026-12-28 11:00")

        matches = self.matching.matches_for_shipment(shipment.id)

        self.assertEqual(matches[0].registration_number, "MH12CD5678")
        self.assertLess(matches[0].earliest_pickup, matches[1].earliest_pickup)

    def test_ranks_higher_utilisation_first_when_cost_and_pickup_match(self) -> None:
        self._post_trip("MH12AB1234", "9444444444", "Mumbai", "2026-12-28 12:00")
        self._post_trip("MH12CD5678", "9555555555", "Mumbai", "2026-12-28 12:00")
        shipment = self._post_shipment()

        matches = self.matching.matches_for_shipment(shipment.id)

        self.assertEqual(matches[0].registration_number, "MH12AB1234")
        self.assertGreater(matches[0].utilisation, matches[1].utilisation)

    def test_ranks_tighter_deadline_first_when_other_keys_match(self) -> None:
        trip = self._post_trip("MH12AB1234", "9444444444", "Mumbai", "2026-12-28 12:00")
        loose = self._post_shipment(pickup_window_end="2026-12-28 18:00")
        tight = self._post_shipment(pickup_window_end="2026-12-28 14:00")

        matches = self.matching.return_loads_for_trip(trip.id)

        self.assertEqual(matches[0].shipment_id, tight.id)
        self.assertEqual(matches[1].shipment_id, loose.id)

    def test_ranked_match_includes_ranking_reasons(self) -> None:
        self._post_trip("MH12AB1234", "9444444444", "Mumbai", "2026-12-28 12:00")
        shipment = self._post_shipment()

        match = self.matching.matches_for_shipment(shipment.id)[0]

        joined = " ".join(match.reasons)
        self.assertIn("estimated cost", joined)
        self.assertIn("earliest pickup", joined)
        self.assertIn("utilisation", joined)
        self.assertIn("deadline slack", joined)
        self.assertEqual(joined.count("earliest pickup"), 1)

    def _add_ready_pair(
        self,
        registration: str,
        vehicle_type: str,
        capacity: str,
        phone: str,
        licence_number: str,
    ) -> None:
        self.fleet.add_vehicle(
            self.provider_id,
            NewVehicle(registration, vehicle_type, capacity),
        )
        add_linked_driver(
            self.fleet,
            self.provider_id,
            NewDriver(phone, phone, "secret1"),
        )
        for document_type in VEHICLE_DOCUMENT_TYPES:
            self.fleet.save_vehicle_document(
                self.provider_id,
                VehicleDocumentDetails(
                    registration,
                    document_type,
                    f"{registration}-{document_type}",
                    FUTURE,
                ),
            )
        save_driver_licence(
            self.fleet,
            phone,
            LicenceDetails(licence_number, "HMV", FUTURE),
        )
        vehicle = self.fleet_repo.find_vehicle_by_registration(registration)
        for document in self.documents.list_vehicle_documents(vehicle.id):
            self.verification.verify_vehicle_document(document.id)
        driver = self.fleet_repo.find_driver_by_phone(phone)
        licence = self.documents.find_licence_by_driver(driver.user_id)
        self.verification.verify_licence(licence.id)

    def _post_trip(
        self,
        registration: str,
        phone: str,
        drop_point: str,
        arrival_time: str,
    ):
        return self.trip_service.post_trip(
            self.provider_id,
            NewTrip(registration, phone, "Pune", drop_point, arrival_time, "30"),
        )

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


if __name__ == "__main__":
    unittest.main()
