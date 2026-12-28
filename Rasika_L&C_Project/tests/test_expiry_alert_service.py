import unittest
from datetime import date, timedelta

from cargomatch.models.fleet import LicenceDetails, NewDriver, NewVehicle, VehicleDocumentDetails
from cargomatch.models.user import NewProvider
from cargomatch.services.auth_service import AuthService
from cargomatch.services.expiry_alert_service import ExpiryAlertService
from cargomatch.services.fleet_service import FleetService
from tests.drivers import add_linked_driver, save_driver_licence
from tests.fakes import (
    FakeDocumentRepository,
    FakeFleetRepository,
    FakeNotificationRepository,
    FakeUserRepository,
)

TODAY = date(2026, 12, 28)


class ExpiryAlertServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        users = FakeUserRepository()
        self.fleet_repo = FakeFleetRepository(users)
        self.documents = FakeDocumentRepository(self.fleet_repo)
        self.notifications = FakeNotificationRepository()
        auth = AuthService(users)
        self.fleet = FleetService(users, self.fleet_repo, self.documents)
        self.alerts = ExpiryAlertService(
            self.documents,
            self.fleet_repo,
            self.notifications,
            lambda: TODAY,
        )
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

    def test_alerts_when_a_document_expires_within_thirty_days(self) -> None:
        soon = (TODAY + timedelta(days=10)).isoformat()
        self.fleet.save_vehicle_document(
            self.provider_id,
            VehicleDocumentDetails("MH12AB1234", "insurance", "INS-1", soon),
        )

        sent = self.alerts.send_alerts()

        self.assertEqual(len(sent), 1)
        self.assertIn("insurance", sent[0].message)
        self.assertEqual(sent[0].user_id, self.provider_id)

    def test_does_not_alert_when_expiry_is_beyond_the_alert_window(self) -> None:
        later = (TODAY + timedelta(days=365)).isoformat()
        self.fleet.save_vehicle_document(
            self.provider_id,
            VehicleDocumentDetails("MH12AB1234", "insurance", "INS-1", later),
        )
        save_driver_licence(
            self.fleet,
            "9444444444",
            LicenceDetails("MH1420110012345", "HMV", later),
        )

        sent = self.alerts.send_alerts()

        self.assertEqual(sent, [])

    def test_alerts_when_a_licence_has_already_expired(self) -> None:
        past = (TODAY - timedelta(days=1)).isoformat()
        save_driver_licence(
            self.fleet,
            "9444444444",
            LicenceDetails("MH1420110012345", "HMV", past),
        )

        sent = self.alerts.send_alerts()

        self.assertEqual(len(sent), 1)
        self.assertIn("Licence for driver 9444444444", sent[0].message)


if __name__ == "__main__":
    unittest.main()
