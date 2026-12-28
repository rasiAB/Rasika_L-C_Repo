import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal

from cargomatch.errors import DuplicateError, EligibilityError, ForbiddenError, ValidationError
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
from cargomatch.services.rating_service import RatingService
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
    FakeRatingRepository,
    FakeShipmentRepository,
    FakeTripRepository,
    FakeUserRepository,
)

FUTURE = (date.today() + timedelta(days=365)).isoformat()
NOW = datetime(2026, 12, 28, 10, 0).astimezone()


class RatingServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        users = FakeUserRepository()
        self.fleet_repo = FakeFleetRepository(users)
        documents = FakeDocumentRepository(self.fleet_repo)
        self.trips = FakeTripRepository()
        self.shipments = FakeShipmentRepository()
        self.bookings = FakeBookingRepository(self.shipments)
        events = FakeEventRepository()
        self.ratings = FakeRatingRepository()
        auth = AuthService(users)
        fleet = FleetService(users, self.fleet_repo, documents)
        verification = VerificationService(documents)
        trip_service = TripService(self.fleet_repo, documents, self.trips)
        shipment_service = ShipmentService(self.shipments)
        holds = HoldService(self.bookings, self.shipments, lambda: NOW)
        matching = MatchingService(
            self.trips,
            self.shipments,
            self.fleet_repo,
            documents,
            self.bookings,
            holds,
        )
        otp_values = iter(["1111", "2222"])
        booking_service = BookingService(
            users,
            self.fleet_repo,
            self.trips,
            self.shipments,
            self.bookings,
            matching,
            holds,
            lambda: NOW,
            events,
            lambda: next(otp_values),
        )
        tracking = TrackingService(self.trips, self.shipments, self.bookings, events)
        self.rating_service = RatingService(
            self.bookings,
            self.shipments,
            self.trips,
            self.ratings,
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
        fleet.add_vehicle(self.provider_id, NewVehicle("MH12AB1234", "closed", "5000"))
        add_linked_driver(fleet, self.provider_id, NewDriver("Suresh", "9444444444", "secret1"))
        driver_id = self.fleet_repo.find_driver_by_phone("9444444444").user_id
        for document_type in VEHICLE_DOCUMENT_TYPES:
            fleet.save_vehicle_document(
                self.provider_id,
                VehicleDocumentDetails(
                    "MH12AB1234",
                    document_type,
                    f"{document_type}-1",
                    FUTURE,
                ),
            )
        save_driver_licence(
            fleet,
            "9444444444",
            LicenceDetails("MH1420110012345", "HMV", FUTURE),
        )
        vehicle = self.fleet_repo.find_vehicle_by_registration("MH12AB1234")
        for document in documents.list_vehicle_documents(vehicle.id):
            verification.verify_vehicle_document(document.id)
        licence = documents.find_licence_by_driver(driver_id)
        verification.verify_licence(licence.id)
        trip = trip_service.post_trip(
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
        shipment = shipment_service.post_shipment(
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
        held = booking_service.hold(self.shipper_id, shipment.id, trip.id)
        booking_service.confirm(self.shipper_id, held.id)
        self.confirmed = accept_delivery(self.bookings, held.id)
        self.tracking = tracking
        self.driver_id = driver_id

    def test_rejects_rating_before_delivery(self) -> None:
        with self.assertRaises(EligibilityError):
            self.rating_service.rate(self.shipper_id, self.confirmed.id, 5)

    def test_both_sides_can_rate_once_after_delivery(self) -> None:
        self._deliver()

        shipper_rating = self.rating_service.rate(self.shipper_id, self.confirmed.id, 5)
        provider_rating = self.rating_service.rate(self.provider_id, self.confirmed.id, 4)
        performance = self.rating_service.provider_performance(self.provider_id)

        self.assertEqual(shipper_rating.ratee_id, self.provider_id)
        self.assertEqual(provider_rating.ratee_id, self.shipper_id)
        self.assertEqual(performance.average_rating, Decimal("5.00"))
        self.assertEqual(performance.completed_trips, 1)
        with self.assertRaises(DuplicateError):
            self.rating_service.rate(self.shipper_id, self.confirmed.id, 3)
        with self.assertRaises(ForbiddenError):
            self.rating_service.rate(self.other_id, self.confirmed.id, 5)
        with self.assertRaises(ValidationError):
            self.rating_service.rate(self.provider_id, self.confirmed.id, 6)

    def _deliver(self) -> None:
        self.tracking.confirm_pickup(self.driver_id, self.confirmed.id, "1111")
        self.tracking.confirm_delivery(self.driver_id, self.confirmed.id, "2222")


if __name__ == "__main__":
    unittest.main()
