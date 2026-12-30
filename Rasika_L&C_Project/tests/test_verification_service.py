import unittest
from datetime import date, timedelta

from cargomatch.errors import EligibilityError
from cargomatch.models.fleet import (
    REJECTED,
    VERIFIED,
    LicenceDetails,
    NewDriver,
    NewVehicle,
    VehicleDocumentDetails,
)
from cargomatch.models.user import NewProvider
from cargomatch.services.auth_service import AuthService
from cargomatch.services.fleet_service import FleetService
from cargomatch.services.verification_service import VerificationService
from tests.drivers import add_linked_driver, save_driver_licence
from tests.fakes import FakeDocumentRepository, FakeFleetRepository, FakeUserRepository

FUTURE = (date.today() + timedelta(days=365)).isoformat()
PAST = (date.today() - timedelta(days=1)).isoformat()


class VerificationServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        users = FakeUserRepository()
        fleet_repo = FakeFleetRepository(users)
        self.documents = FakeDocumentRepository(fleet_repo)
        auth = AuthService(users)
        self.fleet = FleetService(users, fleet_repo, self.documents)
        self.verification = VerificationService(self.documents)
        provider = auth.register_provider(
            NewProvider("Ravi", "Ravi Fleet", "9222222222", "secret1")
        )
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

    def test_verifies_unexpired_vehicle_document(self) -> None:
        document = self.fleet.save_vehicle_document(
            self.provider_id,
            VehicleDocumentDetails("MH12AB1234", "insurance", "INS-1", FUTURE),
        )

        verified = self.verification.verify_vehicle_document(document.id)

        self.assertEqual(verified.status, VERIFIED)

    def test_rejects_vehicle_document(self) -> None:
        document = self.fleet.save_vehicle_document(
            self.provider_id,
            VehicleDocumentDetails("MH12AB1234", "insurance", "INS-1", FUTURE),
        )

        rejected = self.verification.reject_vehicle_document(document.id)

        self.assertEqual(rejected.status, REJECTED)

    def test_cannot_verify_expired_vehicle_document(self) -> None:
        document = self.fleet.save_vehicle_document(
            self.provider_id,
            VehicleDocumentDetails("MH12AB1234", "insurance", "INS-1", PAST),
        )

        with self.assertRaises(EligibilityError):
            self.verification.verify_vehicle_document(document.id)

    def test_cannot_verify_expired_licence(self) -> None:
        licence = save_driver_licence(
            self.fleet,
            "9444444444",
            LicenceDetails("MH1420110012345", "HMV", PAST),
        )

        with self.assertRaises(EligibilityError):
            self.verification.verify_licence(licence.id)

    def test_verifies_unexpired_licence(self) -> None:
        licence = save_driver_licence(
            self.fleet,
            "9444444444",
            LicenceDetails("MH1420110012345", "HMV", FUTURE),
        )

        verified = self.verification.verify_licence(licence.id)

        self.assertEqual(verified.status, VERIFIED)

    def test_pending_vehicle_document_includes_registration_number(self) -> None:
        self.fleet.save_vehicle_document(
            self.provider_id,
            VehicleDocumentDetails("MH12AB1234", "insurance", "INS-1", FUTURE),
        )

        pending = self.verification.pending_vehicle_documents()

        self.assertEqual(pending[0].registration_number, "MH12AB1234")

    def test_pending_licence_includes_driver_phone(self) -> None:
        save_driver_licence(
            self.fleet,
            "9444444444",
            LicenceDetails("MH1420110012345", "HMV", FUTURE),
        )

        pending = self.verification.pending_licences()

        self.assertEqual(pending[0].driver_phone, "9444444444")


if __name__ == "__main__":
    unittest.main()
