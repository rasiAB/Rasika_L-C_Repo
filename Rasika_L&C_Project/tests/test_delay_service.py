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
from cargomatch.services.booking_service import BookingService
from cargomatch.services.delay_service import DelayService
from cargomatch.services.fleet_service import FleetService
from cargomatch.services.hold_service import HoldService
from cargomatch.services.matching_service import MatchingService
from cargomatch.services.shipment_service import ShipmentService
from cargomatch.services.trip_service import TripService
from cargomatch.services.verification_service import VerificationService
from tests.drivers import accept_delivery, add_linked_driver, save_driver_licence
from tests.fakes import (
    FakeBookingRepository,
    FakeDocumentRepository,
    FakeEventRepository,
    FakeFleetRepository,
    FakeNotificationRepository,
    FakeShipmentRepository,
    FakeTripRepository,
    FakeUserRepository,
)

FUTURE = (date.today() + timedelta(days=365)).isoformat()
NOW = datetime(2026, 12, 28, 10, 0).astimezone()


class DelayServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        users = FakeUserRepository()
        self.fleet_repo = FakeFleetRepository(users)
        self.documents = FakeDocumentRepository(self.fleet_repo)
        self.trips = FakeTripRepository()
        self.shipments = FakeShipmentRepository()
        self.bookings = FakeBookingRepository(self.shipments)
        self.events = FakeEventRepository()
        self.notifications = FakeNotificationRepository()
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
        otp_values = iter(["1111", "2222", "3333", "4444"])
        self.booking = BookingService(
            users,
            self.fleet_repo,
            self.trips,
            self.shipments,
            self.bookings,
            self.matching,
            holds,
            lambda: NOW,
            self.events,
            lambda: next(otp_values),
        )
        self.delays = DelayService(
            self.trips,
            self.shipments,
            self.bookings,
            self.fleet_repo,
            self.matching,
            self.notifications,
        )
        shipper = auth.register_shipper(
            NewShipper("Asha", "Patil Traders", "9111111111", "secret1")
        )
        provider = auth.register_provider(
            NewProvider("Ravi", "Ravi Fleet", "9222222222", "secret1")
        )
        self.shipper_id = shipper.user_id
        self.provider_id = provider.user_id
        self._add_ready_pair("MH12AB1234", "9444444444", "MH1420110012345")
        self._add_ready_pair("MH12CD5678", "9555555555", "MH1420110019999")
        self.driver_id = self.fleet_repo.find_driver_by_phone("9444444444").user_id

    def test_delay_inside_the_window_notifies_the_new_pickup_time(self) -> None:
        trip = self._post_trip("MH12AB1234", "9444444444")
        shipment = self._post_shipment(pickup_window_end="2026-12-28 16:00")
        held = self.booking.hold(self.shipper_id, shipment.id, trip.id)
        self.booking.confirm(self.shipper_id, held.id)
        accept_delivery(self.bookings, held.id)

        self.delays.report_delay(self.driver_id, trip.id, 20)

        notes = self.delays.notifications_for(self.shipper_id)
        self.assertEqual(self.trips.find_by_id(trip.id).delay_minutes, 20)
        self.assertEqual(len(notes), 1)
        self.assertIn("New earliest pickup", notes[0].message)

    def test_delay_past_the_window_offers_backup_truck_and_another_load(self) -> None:
        trip = self._post_trip("MH12AB1234", "9444444444")
        backup = self._post_trip("MH12CD5678", "9555555555")
        missed = self._post_shipment(pickup_window_end="2026-12-28 14:00")
        waiting = self._post_shipment(
            goods="Steel rods",
            pickup_window_end="2026-12-28 18:00",
        )
        held = self.booking.hold(self.shipper_id, missed.id, trip.id)
        self.booking.confirm(self.shipper_id, held.id)
        accept_delivery(self.bookings, held.id)

        self.delays.report_delay(self.driver_id, trip.id, 90)

        shipper_notes = self.delays.notifications_for(self.shipper_id)
        provider_notes = self.delays.notifications_for(self.provider_id)
        self.assertTrue(any("Next ranked truck: MH12CD5678" in note.message for note in shipper_notes))
        self.assertTrue(
            any(f"shipment {waiting.id}" in note.message for note in provider_notes)
        )
        self.assertEqual(backup.drop_point, "Mumbai")

    def _add_ready_pair(self, registration: str, phone: str, licence_number: str) -> None:
        self.fleet.add_vehicle(
            self.provider_id,
            NewVehicle(registration, "closed", "5000"),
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

    def _post_trip(self, registration: str, phone: str):
        return self.trip_service.post_trip(
            self.provider_id,
            NewTrip(
                registration,
                phone,
                "Pune",
                "Mumbai",
                "2026-12-28 12:00",
                "30",
            ),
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


if __name__ == "__main__":
    unittest.main()
