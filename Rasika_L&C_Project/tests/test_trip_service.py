import unittest
from datetime import date, timedelta

from cargomatch.errors import EligibilityError, ForbiddenError
from cargomatch.models.fleet import (
    VEHICLE_DOCUMENT_TYPES,
    LicenceDetails,
    NewDriver,
    NewVehicle,
    VehicleDocumentDetails,
)
from cargomatch.models.trip import NewTrip
from cargomatch.models.user import NewProvider
from cargomatch.services.auth_service import AuthService
from cargomatch.services.fleet_service import FleetService
from cargomatch.services.trip_service import TripService
from cargomatch.services.verification_service import VerificationService
from tests.drivers import add_linked_driver, save_driver_licence
from tests.fakes import (
    FakeDocumentRepository,
    FakeFleetRepository,
    FakeTripRepository,
    FakeUserRepository,
)

FUTURE = (date.today() + timedelta(days=365)).isoformat()
PAST = (date.today() - timedelta(days=1)).isoformat()


def _trip_details(**overrides: str) -> NewTrip:
    values = {
        "registration_number": "MH12AB1234",
        "driver_phone": "9444444444",
        "origin": "Pune",
        "drop_point": "Mumbai",
        "arrival_time": "2026-12-23 18:00",
        "unload_minutes": "60",
    }
    values.update(overrides)
    return NewTrip(**values)


class TripServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        users = FakeUserRepository()
        self.fleet_repo = FakeFleetRepository(users)
        self.documents = FakeDocumentRepository(self.fleet_repo)
        self.trips = FakeTripRepository()
        auth = AuthService(users)
        self.fleet = FleetService(users, self.fleet_repo, self.documents)
        self.verification = VerificationService(self.documents)
        self.service = TripService(self.fleet_repo, self.documents, self.trips)
        provider = auth.register_provider(
            NewProvider("Ravi", "Ravi Fleet", "9222222222", "secret1")
        )
        other = auth.register_provider(
            NewProvider("Meera", "Meera Fleet", "9333333333", "secret1")
        )
        self.provider_id = provider.user_id
        self.other_id = other.user_id
        self.fleet.add_vehicle(
            self.provider_id,
            NewVehicle("MH12AB1234", "closed", "5000"),
        )
        add_linked_driver(
            self.fleet,
            self.provider_id,
            NewDriver("Suresh", "9444444444", "secret1"),
        )

    def test_posts_trip_when_vehicle_and_driver_are_eligible(self) -> None:
        self._verify_all_papers()

        trip = self.service.post_trip(self.provider_id, _trip_details())

        self.assertEqual(trip.origin, "Pune")
        self.assertEqual(trip.drop_point, "Mumbai")
        self.assertEqual(len(self.service.list_trips(self.provider_id)), 1)

    def test_rejects_trip_when_vehicle_document_is_pending(self) -> None:
        self._store_all_papers()

        with self.assertRaises(EligibilityError):
            self.service.post_trip(self.provider_id, _trip_details())

    def test_rejects_trip_when_licence_is_expired(self) -> None:
        self._store_all_papers(licence_expiry=PAST)
        for document in self.documents.list_vehicle_documents(1):
            self.verification.verify_vehicle_document(document.id)

        with self.assertRaises(EligibilityError):
            self.service.post_trip(self.provider_id, _trip_details())

    def test_rejects_trip_for_another_providers_vehicle(self) -> None:
        self._verify_all_papers()

        with self.assertRaises(ForbiddenError):
            self.service.post_trip(self.other_id, _trip_details())

    def test_rejects_second_unfinished_trip_for_the_same_vehicle(self) -> None:
        self._verify_all_papers()
        add_linked_driver(
            self.fleet,
            self.provider_id,
            NewDriver("Meena", "9555555555", "secret1"),
        )
        save_driver_licence(
            self.fleet,
            "9555555555",
            LicenceDetails("MH1420110019999", "HMV", FUTURE),
        )
        licence = self.documents.find_licence_by_driver(
            self.fleet_repo.find_driver_by_phone("9555555555").user_id
        )
        self.verification.verify_licence(licence.id)
        self.service.post_trip(self.provider_id, _trip_details())

        with self.assertRaises(EligibilityError):
            self.service.post_trip(
                self.provider_id,
                _trip_details(driver_phone="9555555555"),
            )

    def test_rejects_second_unfinished_trip_for_the_same_driver(self) -> None:
        self._verify_all_papers()
        self.fleet.add_vehicle(
            self.provider_id,
            NewVehicle("MH12CD5678", "closed", "5000"),
        )
        for document_type in VEHICLE_DOCUMENT_TYPES:
            self.fleet.save_vehicle_document(
                self.provider_id,
                VehicleDocumentDetails(
                    "MH12CD5678",
                    document_type,
                    f"{document_type}-2",
                    FUTURE,
                ),
            )
        vehicle = self.fleet_repo.find_vehicle_by_registration("MH12CD5678")
        for document in self.documents.list_vehicle_documents(vehicle.id):
            self.verification.verify_vehicle_document(document.id)
        self.service.post_trip(self.provider_id, _trip_details())

        with self.assertRaises(EligibilityError):
            self.service.post_trip(
                self.provider_id,
                _trip_details(registration_number="MH12CD5678"),
            )

    def test_allows_a_new_trip_after_the_previous_trip_is_completed(self) -> None:
        self._verify_all_papers()
        first = self.service.post_trip(self.provider_id, _trip_details())
        self.trips.update_status(first.id, "completed")

        second = self.service.post_trip(self.provider_id, _trip_details())

        self.assertNotEqual(first.id, second.id)

    def _store_all_papers(self, licence_expiry: str = FUTURE) -> None:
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
            LicenceDetails("MH1420110012345", "HMV", licence_expiry),
        )

    def _verify_all_papers(self) -> None:
        self._store_all_papers()
        vehicle = self.fleet_repo.find_vehicle_by_registration("MH12AB1234")
        for document in self.documents.list_vehicle_documents(vehicle.id):
            self.verification.verify_vehicle_document(document.id)
        licence = self.documents.find_licence_by_driver(
            self.fleet_repo.find_driver_by_phone("9444444444").user_id
        )
        self.verification.verify_licence(licence.id)


if __name__ == "__main__":
    unittest.main()
