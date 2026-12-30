import json
import threading
import unittest
from datetime import date, datetime, timedelta
from http import HTTPStatus
from http.client import HTTPConnection

from cargomatch.console.application import App
from cargomatch.formatting import route_label
from cargomatch.models.fleet import (
    VEHICLE_DOCUMENT_TYPES,
    LicenceDetails,
    NewDriver,
    NewVehicle,
    VehicleDocumentDetails,
)
from cargomatch.models.shipment import NewShipment
from cargomatch.models.trip import NewTrip
from cargomatch.models.user import AdminAccount, NewProvider, NewShipper
from cargomatch.services.auth_service import AuthService
from cargomatch.services.booking_service import BookingService
from cargomatch.services.consolidation_service import ConsolidationService
from cargomatch.services.delay_service import DelayService
from cargomatch.services.delivery_service import DeliveryService
from cargomatch.services.expiry_alert_service import ExpiryAlertService
from cargomatch.services.fleet_service import FleetService
from cargomatch.services.hold_service import HoldService
from cargomatch.services.join_service import JoinService
from cargomatch.services.matching_service import MatchingService
from cargomatch.services.rating_service import RatingService
from cargomatch.services.shipment_service import ShipmentService
from cargomatch.services.tracking_service import TrackingService
from cargomatch.services.trip_service import TripService
from cargomatch.services.verification_service import VerificationService
from cargomatch.web.api import Api
from cargomatch.web.server import STATIC_DIR, WebServer
from tests.drivers import add_linked_driver, save_driver_licence
from tests.fakes import (
    FakeBookingRepository,
    FakeDocumentRepository,
    FakeEventRepository,
    FakeFleetRepository,
    FakeJoinRequestRepository,
    FakeNotificationRepository,
    FakeRatingRepository,
    FakeShipmentRepository,
    FakeTripRepository,
    FakeUserRepository,
)

FUTURE = (date.today() + timedelta(days=365)).isoformat()
NOW = datetime(2026, 12, 28, 10, 0).astimezone()
PASSWORD = "secret1"


def _build_app(clock=lambda: NOW) -> App:
    users = FakeUserRepository()
    fleet = FakeFleetRepository(users)
    documents = FakeDocumentRepository(fleet)
    shipments = FakeShipmentRepository()
    trips = FakeTripRepository()
    bookings = FakeBookingRepository(shipments, trips)
    events = FakeEventRepository()
    notes = FakeNotificationRepository()
    deliveries = DeliveryService(trips, shipments, bookings, events, notes, clock)
    joins = JoinService(users, fleet, FakeJoinRequestRepository(users), notes)
    holds = HoldService(bookings, shipments, clock, deliveries)
    matching = MatchingService(trips, shipments, fleet, documents, bookings, holds)
    return App(
        AuthService(users),
        FleetService(users, fleet, documents),
        ShipmentService(shipments),
        TripService(fleet, documents, trips),
        VerificationService(documents),
        matching,
        ConsolidationService(trips, shipments, fleet, bookings, holds, matching),
        BookingService(
            users, fleet, trips, shipments, bookings, matching, holds, clock, events,
            notifications=notes,
        ),
        TrackingService(trips, shipments, bookings, events),
        DelayService(trips, shipments, bookings, fleet, matching, notes),
        ExpiryAlertService(documents, fleet, notes, date.today),
        RatingService(bookings, shipments, trips, FakeRatingRepository()),
        bookings,
        shipments,
        joins,
        deliveries,
    )


class WebApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.app = _build_app()
        self.api = Api(self.app)
        auth = self.app.auth
        auth.seed_admin(AdminAccount("Admin", "9000000001", PASSWORD))
        self.shipper = auth.register_shipper(NewShipper("Asha", "Asha Co", "9111111111", PASSWORD))
        auth.register_shipper(NewShipper("Neha", "Neha Co", "9111111112", PASSWORD))
        self.provider = auth.register_provider(NewProvider("Ravi", "Ravi Co", "9222222222", PASSWORD))
        other = auth.register_provider(NewProvider("Meera", "Meera Co", "9333333333", PASSWORD))
        add_linked_driver(self.app.fleet, other.user_id, NewDriver("Other", "9555555555", PASSWORD))
        self._add_ready_fleet()
        self.trip = self.app.trips.post_trip(
            self.provider.user_id,
            NewTrip("MH12AB1234", "9444444444", "Pune", "Mumbai", "2026-12-28 12:00", "30"),
        )
        self.shipment = self.app.shipments.post_shipment(
            self.shipper.user_id,
            NewShipment(
                "Cotton", "2000", "general", "Mumbai", "Pune",
                "2026-12-28 13:00", "2026-12-28 16:00",
            ),
        )

    def test_login_returns_a_token_for_the_user(self) -> None:
        reply = self.api.handle("/api/login", "", {"phone": "9111111111", "password": PASSWORD})

        self.assertEqual(reply.status, HTTPStatus.OK)
        session = self.api.handle("/api/session", reply.body["token"], {})
        self.assertEqual(session.body["user"]["role"], "shipper")

    def test_wrong_password_is_refused(self) -> None:
        reply = self.api.handle("/api/login", "", {"phone": "9111111111", "password": "wrong1"})

        self.assertEqual(reply.status, HTTPStatus.UNAUTHORIZED)
        self.assertNotIn("token", reply.body)

    def test_each_login_gets_its_own_token(self) -> None:
        first = self._login("9111111111")
        second = self._login("9111111111")

        self.assertNotEqual(first, second)

    def test_requests_without_a_valid_token_are_refused(self) -> None:
        token = self._login("9111111111")
        self.api.handle("/api/logout", token, {})

        self.assertEqual(self._status("/api/session", ""), HTTPStatus.UNAUTHORIZED)
        self.assertEqual(self._status("/api/session", token), HTTPStatus.UNAUTHORIZED)

    def test_register_signs_in_and_refuses_admin_role(self) -> None:
        details = {"name": "Kiran", "business_name": "K Co", "phone": "9666666666", "password": PASSWORD}

        created = self.api.handle("/api/register", "", {**details, "role": "provider"})
        refused = self.api.handle("/api/register", "", {**details, "role": "admin"})

        self.assertEqual(created.body["user"]["role"], "provider")
        self.assertEqual(refused.status, HTTPStatus.BAD_REQUEST)

    def test_other_roles_cannot_use_role_actions(self) -> None:
        cases = (
            ("9111111111", "/api/admin/verify-document"),
            ("9111111111", "/api/provider/vehicles"),
            ("9222222222", "/api/shipper/shipments"),
            ("9444444444", "/api/shipper/otps"),
            ("9444444444", "/api/rate"),
            ("9000000001", "/api/bookings"),
            ("9222222222", "/api/driver/pickup"),
            ("9222222222", "/api/driver/save-licence"),
            ("9444444444", "/api/provider/invite-driver"),
        )
        for phone, path in cases:
            with self.subTest(phone=phone, path=path):
                self.assertEqual(self._status(path, self._login(phone)), HTTPStatus.FORBIDDEN)

    def test_shipper_cannot_use_another_shippers_shipment(self) -> None:
        token = self._login("9111111112")
        body = {"shipment_id": self.shipment.id, "trip_id": self.trip.id}

        self.assertEqual(self._status("/api/shipper/matches", token, body), HTTPStatus.FORBIDDEN)
        self.assertEqual(self._status("/api/shipper/hold", token, body), HTTPStatus.FORBIDDEN)
        listed = self.api.handle("/api/shipper/shipments", token, {})
        self.assertEqual(listed.body["shipments"], [])

    def test_outsiders_cannot_use_a_booking(self) -> None:
        booking_id = self._confirmed_booking()
        body = {"booking_id": booking_id, "otp": "1234", "score": 5}
        cases = (
            ("9111111112", "/api/shipper/confirm"),
            ("9111111112", "/api/shipper/otps"),
            ("9111111112", "/api/contacts"),
            ("9111111112", "/api/tracking"),
            ("9111111112", "/api/rate"),
            ("9333333333", "/api/contacts"),
            ("9555555555", "/api/driver/pickup"),
            ("9555555555", "/api/driver/delivery"),
            ("9555555555", "/api/driver/accept"),
            ("9555555555", "/api/driver/reject"),
        )
        for phone, path in cases:
            with self.subTest(phone=phone, path=path):
                token = self._login(phone)
                self.assertEqual(self._status(path, token, body), HTTPStatus.FORBIDDEN)
                listed = self.api.handle("/api/bookings", token, {})
                self.assertEqual(listed.body["bookings"], [])

    def test_provider_and_driver_cannot_use_another_trip(self) -> None:
        provider = self._login("9333333333")
        driver = self._login("9555555555")
        body = {"trip_id": self.trip.id, "delay_minutes": 10}

        self.assertEqual(self._status("/api/provider/return-loads", provider, body), HTTPStatus.FORBIDDEN)
        self.assertEqual(self._status("/api/provider/consolidate", provider, body), HTTPStatus.FORBIDDEN)
        self.assertEqual(self._status("/api/driver/delay", driver, body), HTTPStatus.FORBIDDEN)

    def test_provider_cannot_store_documents_for_another_fleet(self) -> None:
        token = self._login("9333333333")
        body = {
            "registration_number": "MH12AB1234",
            "document_type": "insurance",
            "document_number": "X-1",
            "expiry_date": FUTURE,
        }

        self.assertEqual(self._status("/api/provider/store-document", token, body), HTTPStatus.FORBIDDEN)

    def test_booking_list_hides_otps(self) -> None:
        booking_id = self._confirmed_booking()
        driver = self._login("9444444444")
        shipper = self._login("9111111111")

        listed = self.api.handle("/api/bookings", driver, {})
        otps = self.api.handle("/api/shipper/otps", shipper, {"booking_id": booking_id})

        self.assertNotIn("pickup_otp", listed.body["bookings"][0])
        self.assertEqual(len(otps.body["pickup_otp"]), 4)

    def test_datetime_picker_values_are_accepted(self) -> None:
        reply = self.api.handle(
            "/api/shipper/post-shipment",
            self._login("9111111111"),
            {
                "goods": "Tiles",
                "weight_kg": "500",
                "handling_type": "general",
                "pickup_location": "Pune",
                "drop_location": "Mumbai",
                "pickup_window_start": "2026-12-29T09:00",
                "pickup_window_end": "2026-12-29T12:00",
            },
        )

        self.assertEqual(reply.status, HTTPStatus.OK)
        self.assertEqual(reply.body["shipment"]["route"], "Pune to Mumbai")

    def test_invalid_id_is_a_bad_request(self) -> None:
        status = self._status("/api/shipper/matches", self._login("9111111111"), {"shipment_id": "x"})

        self.assertEqual(status, HTTPStatus.BAD_REQUEST)

    def _login(self, phone: str) -> str:
        reply = self.api.handle("/api/login", "", {"phone": phone, "password": PASSWORD})
        return reply.body["token"]

    def _status(self, path: str, token: str, body: dict | None = None) -> HTTPStatus:
        return self.api.handle(path, token, body or {}).status

    def _confirmed_booking(self) -> int:
        held = self.app.booking.hold(self.shipper.user_id, self.shipment.id, self.trip.id)
        confirmed = self.app.booking.confirm(self.shipper.user_id, held.id)
        return self.app.deliveries.accept(self.trip.driver_id, confirmed.id).id

    def _add_ready_fleet(self) -> None:
        fleet = self.app.fleet
        verification = self.app.verification
        owner = self.provider.user_id
        fleet.add_vehicle(owner, NewVehicle("MH12AB1234", "closed", "5000"))
        add_linked_driver(fleet, owner, NewDriver("Suresh", "9444444444", PASSWORD))
        for document_type in VEHICLE_DOCUMENT_TYPES:
            document = fleet.save_vehicle_document(
                owner, VehicleDocumentDetails("MH12AB1234", document_type, f"{document_type}-1", FUTURE)
            )
            verification.verify_vehicle_document(document.id)
        licence = save_driver_licence(fleet, "9444444444", LicenceDetails("LIC-1", "HMV", FUTURE))
        verification.verify_licence(licence.id)


class WebServerTest(unittest.TestCase):
    def setUp(self) -> None:
        app = _build_app()
        app.auth.register_shipper(NewShipper("Asha", "Asha Co", "9111111111", PASSWORD))
        self.server = WebServer(("127.0.0.1", 0), Api(app))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_serves_the_page_and_refuses_other_files(self) -> None:
        self.assertEqual(self._request("GET", "/")[0], HTTPStatus.OK)
        self.assertEqual(self._request("GET", "/../config.py")[0], HTTPStatus.NOT_FOUND)

    def test_login_over_http_uses_the_bearer_token(self) -> None:
        _, body = self._request("POST", "/api/login", {"phone": "9111111111", "password": PASSWORD})
        token = json.loads(body)["token"]

        status, session = self._request("POST", "/api/session", {}, token)

        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(json.loads(session)["user"]["name"], "Asha")

    def test_page_script_does_not_use_inner_html(self) -> None:
        script = (STATIC_DIR / "app.js").read_text(encoding="utf-8")

        self.assertNotIn("innerHTML", script)
        self.assertIn("sessionStorage", script)

    def test_route_label_has_spaces(self) -> None:
        self.assertEqual(route_label("Pune", "Mumbai"), "Pune to Mumbai")

    def _request(self, method: str, path: str, body: dict | None = None, token: str = ""):
        connection = HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        payload = json.dumps(body) if body is not None else None
        try:
            connection.request(method, path, payload, headers)
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
