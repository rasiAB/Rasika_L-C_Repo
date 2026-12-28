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
from cargomatch.services.tracking_service import TrackingService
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


class TrackingServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        users = FakeUserRepository()
        self.fleet_repo = FakeFleetRepository(users)
        self.documents = FakeDocumentRepository(self.fleet_repo)
        self.trips = FakeTripRepository()
        self.shipments = FakeShipmentRepository()
        self.bookings = FakeBookingRepository(self.shipments)
        self.events = FakeEventRepository()
        auth = AuthService(users)
        self.fleet = FleetService(users, self.fleet_repo, self.documents)
        verification = VerificationService(self.documents)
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
        otp_values = iter(["1111", "2222"])
        self.booking = BookingService(
            users,
            self.fleet_repo,
            self.trips,
            self.shipments,
            self.bookings,
            matching,
            holds,
            lambda: NOW,
            self.events,
            lambda: next(otp_values),
        )
        self.tracking = TrackingService(
            self.trips,
            self.shipments,
            self.bookings,
            self.events,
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
            verification.verify_vehicle_document(document.id)
        licence = self.documents.find_licence_by_driver(self.driver_id)
        verification.verify_licence(licence.id)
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
        shipment = self.shipment_service.post_shipment(
            self.shipper_id,
            NewShipment(
                "Cotton bales",
                "2000",
                "general",
                "Mumbai",
                "Pune",
                "2026-12-28 13:00",
                "2026-12-28 16:00",
            ),
        )
        held = self.booking.hold(self.shipper_id, shipment.id, self.trip.id)
        self.booking.confirm(self.shipper_id, held.id)
        self.confirmed = accept_delivery(self.bookings, held.id)
        self.shipment_id = shipment.id

    def test_shipper_sees_four_digit_otps_after_acceptance(self) -> None:
        pickup_otp, delivery_otp = self.tracking.otps_for_shipper(
            self.shipper_id,
            self.confirmed.id,
        )

        self.assertEqual(pickup_otp, "1111")
        self.assertEqual(delivery_otp, "2222")
        with self.assertRaises(ForbiddenError):
            self.tracking.otps_for_shipper(self.other_id, self.confirmed.id)

    def test_driver_pickup_and_delivery_otps_update_tracking(self) -> None:
        with self.assertRaises(EligibilityError):
            self.tracking.confirm_pickup(self.driver_id, self.confirmed.id, "0000")

        self.tracking.confirm_pickup(self.driver_id, self.confirmed.id, "1111")
        self.assertEqual(self.shipments.find_by_id(self.shipment_id).status, "picked_up")
        self.assertEqual(self.trips.find_by_id(self.trip.id).status, "in_progress")

        delivered = self.tracking.confirm_delivery(
            self.driver_id,
            self.confirmed.id,
            "2222",
        )
        history = self.tracking.history(self.shipper_id, self.confirmed.id)

        self.assertEqual(delivered.status, "completed")
        self.assertEqual(self.shipments.find_by_id(self.shipment_id).status, "delivered")
        self.assertEqual(self.trips.find_by_id(self.trip.id).status, "completed")
        self.assertEqual(
            [event.event_type for event in history],
            ["confirmed", "picked_up", "delivered"],
        )


if __name__ == "__main__":
    unittest.main()
