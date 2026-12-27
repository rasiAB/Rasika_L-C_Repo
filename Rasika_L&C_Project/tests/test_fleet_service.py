import unittest
from datetime import date, timedelta

from cargomatch.errors import DuplicateError, ForbiddenError, ValidationError
from cargomatch.models.fleet import (
    PENDING,
    VERIFIED,
    LicenceDetails,
    NewDriver,
    NewVehicle,
    VehicleDocumentDetails,
)
from cargomatch.models.user import NewProvider
from cargomatch.services.auth_service import AuthService
from cargomatch.services.fleet_service import FleetService
from tests.fakes import FakeDocumentRepository, FakeFleetRepository, FakeUserRepository

FUTURE = (date.today() + timedelta(days=365)).isoformat()


class FleetServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.users = FakeUserRepository()
        self.fleet_repo = FakeFleetRepository(self.users)
        self.documents = FakeDocumentRepository(self.fleet_repo)
        self.auth = AuthService(self.users)
        self.fleet = FleetService(self.users, self.fleet_repo, self.documents)
        self.provider = self.auth.register_provider(
            NewProvider("Ravi", "Ravi Fleet", "9222222222", "secret1")
        )
        self.other = self.auth.register_provider(
            NewProvider("Meera", "Meera Fleet", "9333333333", "secret1")
        )

    def test_adds_vehicle_with_positive_capacity(self) -> None:
        vehicle = self.fleet.add_vehicle(
            self.provider.user_id,
            NewVehicle("mh12ab1234", "closed", "5000"),
        )

        self.assertEqual(vehicle.registration_number, "MH12AB1234")
        self.assertEqual(vehicle.provider_id, self.provider.user_id)

    def test_rejects_zero_capacity(self) -> None:
        with self.assertRaises(ValidationError):
            self.fleet.add_vehicle(
                self.provider.user_id,
                NewVehicle("MH12AB1234", "closed", "0"),
            )

    def test_rejects_duplicate_registration_number(self) -> None:
        self.fleet.add_vehicle(
            self.provider.user_id,
            NewVehicle("MH12AB1234", "closed", "5000"),
        )

        with self.assertRaises(DuplicateError):
            self.fleet.add_vehicle(
                self.other.user_id,
                NewVehicle("MH12AB1234", "open", "3000"),
            )

    def test_adds_driver_account(self) -> None:
        driver = self.fleet.add_driver(
            self.provider.user_id,
            NewDriver("Suresh", "9444444444", "secret1"),
        )

        self.assertEqual(driver.provider_id, self.provider.user_id)
        self.assertEqual(self.users.find_by_phone("9444444444").role, "driver")

    def test_new_vehicle_document_starts_pending(self) -> None:
        self.fleet.add_vehicle(
            self.provider.user_id,
            NewVehicle("MH12AB1234", "closed", "5000"),
        )

        document = self.fleet.save_vehicle_document(
            self.provider.user_id,
            VehicleDocumentDetails("MH12AB1234", "insurance", "INS-1", FUTURE),
        )

        self.assertEqual(document.status, PENDING)

    def test_updated_vehicle_document_returns_to_pending(self) -> None:
        self.fleet.add_vehicle(
            self.provider.user_id,
            NewVehicle("MH12AB1234", "closed", "5000"),
        )
        saved = self.fleet.save_vehicle_document(
            self.provider.user_id,
            VehicleDocumentDetails("MH12AB1234", "insurance", "INS-1", FUTURE),
        )
        saved.status = VERIFIED

        updated = self.fleet.save_vehicle_document(
            self.provider.user_id,
            VehicleDocumentDetails("MH12AB1234", "insurance", "INS-2", FUTURE),
        )

        self.assertEqual(updated.status, PENDING)
        self.assertEqual(updated.document_number, "INS-2")

    def test_provider_cannot_store_document_for_another_providers_vehicle(self) -> None:
        self.fleet.add_vehicle(
            self.provider.user_id,
            NewVehicle("MH12AB1234", "closed", "5000"),
        )

        with self.assertRaises(ForbiddenError):
            self.fleet.save_vehicle_document(
                self.other.user_id,
                VehicleDocumentDetails("MH12AB1234", "insurance", "INS-1", FUTURE),
            )

    def test_new_licence_starts_pending(self) -> None:
        self.fleet.add_driver(
            self.provider.user_id,
            NewDriver("Suresh", "9444444444", "secret1"),
        )

        licence = self.fleet.save_licence(
            self.provider.user_id,
            LicenceDetails("9444444444", "MH1420110012345", "HMV", FUTURE),
        )

        self.assertEqual(licence.status, PENDING)

    def test_updated_licence_returns_to_pending(self) -> None:
        self.fleet.add_driver(
            self.provider.user_id,
            NewDriver("Suresh", "9444444444", "secret1"),
        )
        saved = self.fleet.save_licence(
            self.provider.user_id,
            LicenceDetails("9444444444", "MH1420110012345", "HMV", FUTURE),
        )
        saved.status = VERIFIED

        updated = self.fleet.save_licence(
            self.provider.user_id,
            LicenceDetails("9444444444", "MH1420110012345", "HMV", FUTURE),
        )

        self.assertEqual(updated.status, PENDING)

    def test_rejects_duplicate_licence_number(self) -> None:
        self.fleet.add_driver(
            self.provider.user_id,
            NewDriver("Suresh", "9444444444", "secret1"),
        )
        self.fleet.add_driver(
            self.provider.user_id,
            NewDriver("Kiran", "9555555555", "secret1"),
        )
        self.fleet.save_licence(
            self.provider.user_id,
            LicenceDetails("9444444444", "MH1420110012345", "HMV", FUTURE),
        )

        with self.assertRaises(DuplicateError):
            self.fleet.save_licence(
                self.provider.user_id,
                LicenceDetails("9555555555", "MH1420110012345", "HMV", FUTURE),
            )


if __name__ == "__main__":
    unittest.main()
