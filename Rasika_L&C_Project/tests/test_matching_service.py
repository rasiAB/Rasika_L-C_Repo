import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal

from cargomatch.models.booking import Booking
from cargomatch.models.fleet import (
    VEHICLE_DOCUMENT_TYPES,
    LicenceDetails,
    NewDriver,
    NewVehicle,
    VehicleDocumentDetails,
)
from cargomatch.models.shipment import NewShipment
from cargomatch.models.trip import NewTrip, Trip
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


def _aware(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d %H:%M").astimezone()


class MatchingServiceTest(unittest.TestCase):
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

    def test_matches_when_documents_type_capacity_and_time_fit(self) -> None:
        self._post_trip()
        shipment = self._post_shipment()

        matches = self.matching.matches_for_shipment(shipment.id)

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].registration_number, "MH12AB1234")
        self.assertEqual(matches[0].earliest_pickup, _aware("2026-12-28 13:00"))

    def test_rejects_match_when_documents_are_not_verified(self) -> None:
        vehicle = self.fleet_repo.find_vehicle_by_registration("MH12AB1234")
        for document in self.documents.list_vehicle_documents(vehicle.id):
            self.documents.update_vehicle_document_status(document.id, "pending")
        self._post_open_trip()
        shipment = self._post_shipment()

        matches = self.matching.matches_for_shipment(shipment.id)

        self.assertEqual(matches, [])

    def test_rejects_open_vehicle_for_fragile_goods(self) -> None:
        self.fleet_repo.find_vehicle_by_registration("MH12AB1234").vehicle_type = "open"
        self._post_trip()
        shipment = self._post_shipment(handling_type="fragile")

        matches = self.matching.matches_for_shipment(shipment.id)

        self.assertEqual(matches, [])

    def test_matches_refrigerated_vehicle_for_perishable_goods(self) -> None:
        self.fleet_repo.find_vehicle_by_registration("MH12AB1234").vehicle_type = (
            "refrigerated"
        )
        self._post_trip()
        shipment = self._post_shipment(handling_type="perishable")

        matches = self.matching.matches_for_shipment(shipment.id)

        self.assertEqual(len(matches), 1)

    def test_rejects_when_weight_exceeds_free_capacity(self) -> None:
        self._post_trip()
        shipment = self._post_shipment(weight_kg="6000")

        matches = self.matching.matches_for_shipment(shipment.id)

        self.assertEqual(matches, [])

    def test_unloading_time_can_push_reach_past_the_pickup_window(self) -> None:
        self._post_trip(unload_minutes="180")
        shipment = self._post_shipment(
            pickup_window_start="2026-12-28 12:00",
            pickup_window_end="2026-12-28 14:00",
        )

        matches = self.matching.matches_for_shipment(shipment.id)

        self.assertEqual(matches, [])

    def test_shorter_unload_keeps_the_same_window_reachable(self) -> None:
        self._post_trip(unload_minutes="30")
        shipment = self._post_shipment(
            pickup_window_start="2026-12-28 12:00",
            pickup_window_end="2026-12-28 14:00",
        )

        matches = self.matching.matches_for_shipment(shipment.id)

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].reach_time, _aware("2026-12-28 12:45"))

    def test_earliest_pickup_is_later_of_reach_time_and_window_start(self) -> None:
        self._post_trip()
        shipment = self._post_shipment(
            pickup_window_start="2026-12-28 14:00",
            pickup_window_end="2026-12-28 16:00",
        )

        matches = self.matching.matches_for_shipment(shipment.id)

        self.assertEqual(matches[0].reach_time, _aware("2026-12-28 12:45"))
        self.assertEqual(matches[0].earliest_pickup, _aware("2026-12-28 14:00"))

    def test_delay_minutes_are_included_in_reach_time(self) -> None:
        trip = self._post_trip()
        stored = self.trips.find_by_id(trip.id)
        stored.delay_minutes = 90
        shipment = self._post_shipment(
            pickup_window_start="2026-12-28 12:00",
            pickup_window_end="2026-12-28 14:00",
        )

        matches = self.matching.matches_for_shipment(shipment.id)

        self.assertEqual(matches, [])

    def test_hides_pickup_beyond_the_detour_limit(self) -> None:
        self._post_trip()
        shipment = self._post_shipment(
            pickup_location="Mumbai Far",
            drop_location="Pune",
        )

        matches = self.matching.matches_for_shipment(shipment.id)

        self.assertEqual(matches, [])

    def test_allows_outskirts_pickup_within_the_detour_limit(self) -> None:
        self._post_trip()
        near = self._post_shipment(
            pickup_location="Mumbai",
            drop_location="Pune",
            pickup_window_end="2026-12-28 18:00",
        )
        outskirts = self._post_shipment(
            pickup_location="Mumbai Outskirts",
            drop_location="Pune",
            pickup_window_end="2026-12-28 18:00",
        )

        near_match = self.matching.matches_for_shipment(near.id)[0]
        outskirts_match = self.matching.matches_for_shipment(outskirts.id)[0]

        self.assertEqual(near_match.detour_km, Decimal("0.00"))
        self.assertGreater(outskirts_match.detour_km, Decimal("0"))
        self.assertLessEqual(outskirts_match.detour_km, Decimal("30"))
        self.assertGreater(outskirts_match.estimated_cost, near_match.estimated_cost)

    def test_return_load_uses_the_same_detour_limit(self) -> None:
        trip = self._post_trip()
        self._post_shipment(
            pickup_location="Mumbai Outskirts",
            drop_location="Pune",
            pickup_window_end="2026-12-28 18:00",
        )
        self._post_shipment(
            pickup_location="Pune",
            drop_location="Mumbai",
            pickup_window_start="2026-12-28 16:00",
            pickup_window_end="2026-12-28 20:00",
        )

        matches = self.matching.return_loads_for_trip(trip.id)

        pickups = [self.shipments.find_by_id(match.shipment_id).pickup_location for match in matches]
        self.assertEqual(pickups, ["Mumbai Outskirts"])

    def test_releases_expired_hold_before_matching(self) -> None:
        trip = self._post_trip()
        held = self._post_shipment(weight_kg="4000")
        waiting = self._post_shipment(weight_kg="2000")
        self._hold(trip.id, held.id, expires_at=NOW - timedelta(minutes=1))

        matches = self.matching.matches_for_shipment(waiting.id)

        self.assertEqual(self.shipments.find_by_id(held.id).status, "posted")
        self.assertEqual(self.bookings.find_by_id(1).status, "cancelled")
        self.assertEqual(len(matches), 1)

    def test_active_hold_reduces_free_capacity(self) -> None:
        trip = self._post_trip()
        held = self._post_shipment(weight_kg="4000")
        waiting = self._post_shipment(weight_kg="2000")
        self._hold(trip.id, held.id, expires_at=NOW + timedelta(minutes=10))

        matches = self.matching.matches_for_shipment(waiting.id)

        self.assertEqual(matches, [])

    def _post_trip(self, unload_minutes: str = "30"):
        return self.trip_service.post_trip(
            self.provider_id,
            NewTrip(
                "MH12AB1234",
                "9444444444",
                "Pune",
                "Mumbai",
                "2026-12-28 12:00",
                unload_minutes,
            ),
        )

    def _post_open_trip(self) -> None:
        self.trips.save(
            Trip(
                id=0,
                provider_id=self.provider_id,
                vehicle_id=1,
                driver_id=self.fleet_repo.find_driver_by_phone("9444444444").user_id,
                origin="Pune",
                drop_point="Mumbai",
                arrival_time=_aware("2026-12-28 12:00"),
                unload_minutes=30,
            )
        )

    def _post_shipment(self, **overrides: str):
        values = {
            "goods": "Cotton bales",
            "weight_kg": "2000",
            "handling_type": "general",
            "pickup_location": "Mumbai",
            "drop_location": "Pune",
            "pickup_window_start": "2026-12-28 13:00",
            "pickup_window_end": "2026-12-28 16:00",
        }
        values.update(overrides)
        return self.shipment_service.post_shipment(self.shipper_id, NewShipment(**values))

    def _hold(self, trip_id: int, shipment_id: int, expires_at: datetime) -> None:
        self.bookings.save(
            Booking(
                id=0,
                trip_id=trip_id,
                shipment_id=shipment_id,
                status="held",
                hold_expires_at=expires_at,
                pickup_otp="",
                delivery_otp="",
                estimated_cost=Decimal("1000"),
                extra_distance_km=Decimal("0"),
                earliest_pickup=_aware("2026-12-28 13:00"),
            )
        )
        self.shipments.update_status(shipment_id, "held")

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
