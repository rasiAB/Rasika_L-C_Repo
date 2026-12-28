import unittest
from datetime import date, datetime, timedelta

from cargomatch.errors import EligibilityError, ForbiddenError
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
    FakeShipmentRepository,
    FakeTripRepository,
    FakeUserRepository,
)

FUTURE = (date.today() + timedelta(days=365)).isoformat()
NOW = datetime(2026, 12, 28, 10, 0).astimezone()


class BookingServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.users = FakeUserRepository()
        self.fleet_repo = FakeFleetRepository(self.users)
        self.documents = FakeDocumentRepository(self.fleet_repo)
        self.trips = FakeTripRepository()
        self.shipments = FakeShipmentRepository()
        self.bookings = FakeBookingRepository(self.shipments)
        auth = AuthService(self.users)
        self.fleet = FleetService(self.users, self.fleet_repo, self.documents)
        self.verification = VerificationService(self.documents)
        self.trip_service = TripService(self.fleet_repo, self.documents, self.trips)
        self.shipment_service = ShipmentService(self.shipments)
        self.now = NOW
        holds = HoldService(self.bookings, self.shipments, lambda: self.now)
        matching = MatchingService(
            self.trips,
            self.shipments,
            self.fleet_repo,
            self.documents,
            self.bookings,
            holds,
        )
        self.events = FakeEventRepository()
        otp_values = iter(["1111", "2222", "3333", "4444", "5555", "6666"])
        self.booking = BookingService(
            self.users,
            self.fleet_repo,
            self.trips,
            self.shipments,
            self.bookings,
            matching,
            holds,
            lambda: self.now,
            self.events,
            lambda: next(otp_values),
        )
        shipper = auth.register_shipper(
            NewShipper("Asha", "Patil Traders", "9111111111", "secret1")
        )
        other = auth.register_shipper(
            NewShipper("Neha", "Neha Traders", "9111111112", "secret1")
        )
        provider = auth.register_provider(
            NewProvider("Ravi", "Ravi Fleet", "9222222222", "secret1")
        )
        self.shipper_id = shipper.user_id
        self.other_id = other.user_id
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
        self.driver_id = self.fleet_repo.find_driver_by_phone("9444444444").user_id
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

    def test_hold_lasts_fifteen_minutes_and_marks_shipment_held(self) -> None:
        shipment = self._post_shipment()

        booking = self.booking.hold(self.shipper_id, shipment.id, self.trip.id)

        self.assertEqual(booking.status, "held")
        self.assertEqual(booking.hold_expires_at, NOW + timedelta(minutes=15))
        self.assertEqual(self.shipments.find_by_id(shipment.id).status, "held")

    def test_rejects_second_hold_for_the_same_shipment(self) -> None:
        shipment = self._post_shipment()
        self.booking.hold(self.shipper_id, shipment.id, self.trip.id)

        with self.assertRaises(EligibilityError):
            self.booking.hold(self.shipper_id, shipment.id, self.trip.id)

    def test_rejects_hold_that_would_overload_the_trip(self) -> None:
        first = self._post_shipment(weight_kg="4000")
        second = self._post_shipment(weight_kg="2000")
        self.booking.hold(self.shipper_id, first.id, self.trip.id)

        with self.assertRaises(EligibilityError):
            self.booking.hold(self.shipper_id, second.id, self.trip.id)

    def test_confirm_shares_contacts_only_with_booking_parties(self) -> None:
        shipment = self._post_shipment()
        booking = self.booking.hold(self.shipper_id, shipment.id, self.trip.id)

        with self.assertRaises(EligibilityError):
            self.booking.shared_contacts(self.shipper_id, booking.id)

        self.booking.confirm(self.shipper_id, booking.id)
        confirmed = accept_delivery(self.bookings, booking.id)
        contacts = self.booking.shared_contacts(self.shipper_id, confirmed.id)
        driver_contacts = self.booking.shared_contacts(self.driver_id, confirmed.id)

        self.assertEqual(confirmed.status, "confirmed")
        self.assertEqual(self.shipments.find_by_id(shipment.id).status, "booked")
        self.assertEqual(contacts.driver_phone, "9444444444")
        self.assertEqual(contacts.registration_number, "MH12AB1234")
        self.assertEqual(driver_contacts.shipper_phone, "9111111111")
        with self.assertRaises(ForbiddenError):
            self.booking.shared_contacts(self.other_id, confirmed.id)

    def test_expired_hold_returns_shipment_to_posted_and_cannot_be_confirmed(self) -> None:
        shipment = self._post_shipment()
        booking = self.booking.hold(self.shipper_id, shipment.id, self.trip.id)
        self.now = NOW + timedelta(minutes=16)

        with self.assertRaises(EligibilityError):
            self.booking.confirm(self.shipper_id, booking.id)

        self.assertEqual(self.bookings.find_by_id(booking.id).status, "cancelled")
        self.assertEqual(self.shipments.find_by_id(shipment.id).status, "posted")

    def test_confirm_rechecks_documents(self) -> None:
        shipment = self._post_shipment()
        booking = self.booking.hold(self.shipper_id, shipment.id, self.trip.id)
        vehicle = self.fleet_repo.find_vehicle_by_registration("MH12AB1234")
        for document in self.documents.list_vehicle_documents(vehicle.id):
            self.documents.update_vehicle_document_status(document.id, "pending")

        with self.assertRaises(EligibilityError):
            self.booking.confirm(self.shipper_id, booking.id)

    def test_confirm_rechecks_time_after_a_delay(self) -> None:
        shipment = self._post_shipment(pickup_window_end="2026-12-28 14:00")
        booking = self.booking.hold(self.shipper_id, shipment.id, self.trip.id)
        self.trips.find_by_id(self.trip.id).delay_minutes = 90

        with self.assertRaises(EligibilityError):
            self.booking.confirm(self.shipper_id, booking.id)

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
        licence = self.documents.find_licence_by_driver(self.driver_id)
        self.verification.verify_licence(licence.id)


if __name__ == "__main__":
    unittest.main()
