import io
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from unittest.mock import patch

from cargomatch.console.menus import run_admin_menu, run_provider_menu
from cargomatch.models.fleet import LicenceDetails, NewDriver, NewVehicle, VehicleDocumentDetails
from cargomatch.models.user import NewProvider, Session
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


class ConsoleActionTest(unittest.TestCase):
    def setUp(self) -> None:
        users = FakeUserRepository()
        self.fleet_repo = FakeFleetRepository(users)
        self.documents = FakeDocumentRepository(self.fleet_repo)
        auth = AuthService(users)
        self.fleet = FleetService(users, self.fleet_repo, self.documents)
        self.trips = TripService(self.fleet_repo, self.documents, FakeTripRepository())
        self.verification = VerificationService(self.documents)
        provider = auth.register_provider(
            NewProvider("Ravi", "Ravi Fleet", "9222222222", "secret1")
        )
        self.session = Session(provider.user_id, provider.name, provider.phone, provider.role)
        self.fleet.add_vehicle(
            self.session.user_id,
            NewVehicle("MH12AB1234", "closed", "5000"),
        )
        add_linked_driver(
            self.fleet,
            self.session.user_id,
            NewDriver("Suresh", "9444444444", "secret1"),
        )

    def test_missing_vehicle_returns_to_the_menu(self) -> None:
        answers = iter(["3", "MH00XX0000", "1", "INS-1", FUTURE, "15"])
        output = self._run_provider(answers)

        self.assertIn("Vehicle not found: MH00XX0000", output)
        self.assertEqual(output.count("Provider menu"), 2)

    def test_unverified_trip_returns_to_the_menu(self) -> None:
        self._store_papers(FUTURE)
        answers = iter(
            [
                "7",
                "MH12AB1234",
                "9444444444",
                "1",
                "2",
                "2026-12-24 18:00",
                "45",
                "15",
            ]
        )
        output = self._run_provider(answers)

        self.assertIn("is not verified", output)
        self.assertEqual(output.count("Provider menu"), 2)

    def test_back_leaves_the_trip_form(self) -> None:
        answers = iter(["7", "back", "15"])
        output = self._run_provider(answers)

        self.assertNotIn("Trip", output)
        self.assertEqual(output.count("Provider menu"), 2)

    def test_expired_verify_returns_to_the_admin_menu(self) -> None:
        document = self.fleet.save_vehicle_document(
            self.session.user_id,
            VehicleDocumentDetails("MH12AB1234", "insurance", "INS-1", PAST),
        )
        answers = iter(["2", str(document.id), "7"])
        output = io.StringIO()
        with patch("builtins.input", side_effect=lambda _: next(answers)):
            with redirect_stdout(output):
                run_admin_menu(self._admin_app())

        text = output.getvalue()
        self.assertIn("has expired and cannot be verified", text)
        self.assertEqual(text.count("Admin menu"), 2)

    def test_pending_list_shows_registration_and_driver_phone(self) -> None:
        self._store_papers(FUTURE)
        answers = iter(["1", "7"])
        output = io.StringIO()
        with patch("builtins.input", side_effect=lambda _: next(answers)):
            with redirect_stdout(output):
                run_admin_menu(self._admin_app())

        text = output.getvalue()
        self.assertIn("MH12AB1234", text)
        self.assertIn("9444444444", text)

    def _store_papers(self, expiry: str) -> None:
        for document_type in ("registration", "insurance", "fitness", "permit", "pollution"):
            self.fleet.save_vehicle_document(
                self.session.user_id,
                VehicleDocumentDetails("MH12AB1234", document_type, f"{document_type}-1", expiry),
            )
        save_driver_licence(
            self.fleet,
            "9444444444",
            LicenceDetails("MH1420110012345", "HMV", expiry),
        )

    def _run_provider(self, answers) -> str:
        output = io.StringIO()
        with patch("builtins.input", side_effect=lambda _: next(answers)):
            with redirect_stdout(output):
                run_provider_menu(self.session, self._provider_app())
        return output.getvalue()

    def _provider_app(self):
        return type("App", (), {"fleet": self.fleet, "trips": self.trips})()

    def _admin_app(self):
        return type("App", (), {"verification": self.verification})()


if __name__ == "__main__":
    unittest.main()
