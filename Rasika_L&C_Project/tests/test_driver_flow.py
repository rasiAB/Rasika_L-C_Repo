import unittest
from datetime import timedelta
from http import HTTPStatus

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
from cargomatch.web.api import Api
from config import DRIVER_RESPONSE_MINUTES
from tests.test_web_api import FUTURE, NOW, PASSWORD, _build_app


class JoinRequestTest(unittest.TestCase):
    def setUp(self) -> None:
        self.app = _build_app()
        auth = self.app.auth
        self.provider = auth.register_provider(NewProvider("Ravi", "Ravi Co", "9222222222", PASSWORD))
        self.other = auth.register_provider(NewProvider("Meera", "Meera Co", "9333333333", PASSWORD))
        self.driver = auth.register_driver(NewDriver("Suresh", "9444444444", PASSWORD))
        self.joins = self.app.joins

    def test_driver_registers_logs_in_and_saves_own_licence(self) -> None:
        session = self.app.auth.login("9444444444", PASSWORD)
        licence = self.app.fleet.save_licence(session.user_id, LicenceDetails("LIC-1", "HMV", FUTURE))

        self.assertEqual(session.role, "driver")
        self.assertEqual(licence.status, "pending")
        self.assertEqual(self.app.fleet.employer_of(session.user_id), "")

    def test_invite_waits_for_the_driver(self) -> None:
        self.joins.invite(self.provider.user_id, "9444444444")

        received = self.joins.received(self.driver.user_id)
        self.assertEqual(received[0].business_name, "Ravi Co")
        self.assertEqual(self.joins.sent(self.provider.user_id)[0].driver_name, "Suresh")
        self.assertEqual(self.app.fleet.list_drivers(self.provider.user_id), [])

    def test_accepting_links_the_driver(self) -> None:
        invite = self.joins.invite(self.provider.user_id, "9444444444")

        accepted = self.joins.accept(self.driver.user_id, invite.id)

        self.assertEqual(accepted.status, "accepted")
        self.assertEqual(self.app.fleet.employer_of(self.driver.user_id), "Ravi Co")
        self.assertEqual(len(self.app.fleet.list_drivers(self.provider.user_id)), 1)

    def test_declining_leaves_the_driver_free(self) -> None:
        invite = self.joins.invite(self.provider.user_id, "9444444444")

        declined = self.joins.decline(self.driver.user_id, invite.id)

        self.assertEqual(declined.status, "declined")
        self.assertEqual(self.app.fleet.employer_of(self.driver.user_id), "")
        with self.assertRaises(EligibilityError):
            self.joins.accept(self.driver.user_id, invite.id)

    def test_driver_belongs_to_one_provider(self) -> None:
        first = self.joins.invite(self.provider.user_id, "9444444444")
        second = self.joins.invite(self.other.user_id, "9444444444")
        self.joins.accept(self.driver.user_id, first.id)

        with self.assertRaises(EligibilityError):
            self.joins.accept(self.driver.user_id, second.id)
        with self.assertRaises(EligibilityError):
            self.joins.invite(self.other.user_id, "9444444444")
        self.assertEqual(self.app.fleet.employer_of(self.driver.user_id), "Ravi Co")

    def test_invite_needs_a_registered_driver_and_no_open_duplicate(self) -> None:
        with self.assertRaises(EligibilityError):
            self.joins.invite(self.provider.user_id, "9555555555")
        self.joins.invite(self.provider.user_id, "9444444444")
        with self.assertRaises(EligibilityError):
            self.joins.invite(self.provider.user_id, "9444444444")

    def test_only_the_invited_driver_can_answer(self) -> None:
        stranger = self.app.auth.register_driver(NewDriver("Other", "9555555555", PASSWORD))
        invite = self.joins.invite(self.provider.user_id, "9444444444")

        with self.assertRaises(ForbiddenError):
            self.joins.accept(stranger.user_id, invite.id)
        with self.assertRaises(ForbiddenError):
            self.joins.decline(stranger.user_id, invite.id)

    def test_web_driver_registration_and_join(self) -> None:
        api = Api(self.app)
        driver = api.handle(
            "/api/register",
            "",
            {"role": "driver", "name": "Kiran", "phone": "9666666666", "password": PASSWORD},
        ).body["token"]
        provider = api.handle(
            "/api/login", "", {"phone": "9222222222", "password": PASSWORD}
        ).body["token"]

        api.handle("/api/provider/invite-driver", provider, {"phone": "9666666666"})
        invite = api.handle("/api/driver/requests", driver, {}).body["invites"][0]
        api.handle("/api/driver/accept-invite", driver, {"request_id": invite["id"]})

        profile = api.handle("/api/driver/licence", driver, {}).body
        self.assertEqual(profile["employer"], "Ravi Co")
        self.assertIsNone(profile["licence"])


class DeliveryRequestTest(unittest.TestCase):
    def setUp(self) -> None:
        self.now = NOW
        self.app = _build_app(lambda: self.now)
        auth = self.app.auth
        self.shipper = auth.register_shipper(NewShipper("Asha", "Asha Co", "9111111111", PASSWORD))
        self.provider = auth.register_provider(NewProvider("Ravi", "Ravi Co", "9222222222", PASSWORD))
        self.driver = auth.register_driver(NewDriver("Suresh", "9444444444", PASSWORD))
        self._prepare_vehicle_and_driver()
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
        held = self.app.booking.hold(self.shipper.user_id, self.shipment.id, self.trip.id)
        self.booking = self.app.booking.confirm(self.shipper.user_id, held.id)

    def test_confirm_opens_a_timed_delivery_request(self) -> None:
        self.assertTrue(self.booking.awaiting_driver)
        self.assertEqual(
            self.booking.response_due_at,
            NOW + timedelta(minutes=DRIVER_RESPONSE_MINUTES),
        )
        self.assertIn("New delivery request", self._last_note(self.driver))

    def test_nothing_is_shared_before_acceptance(self) -> None:
        booking_id = self.booking.id
        shipper_id = self.shipper.user_id
        driver_id = self.driver.user_id
        actions = (
            lambda: self.app.booking.shared_contacts(shipper_id, booking_id),
            lambda: self.app.booking.shared_contacts(driver_id, booking_id),
            lambda: self.app.tracking.otps_for_shipper(shipper_id, booking_id),
            lambda: self.app.tracking.confirm_pickup(driver_id, booking_id, self.booking.pickup_otp),
            lambda: self.app.delays.report_delay(driver_id, self.trip.id, 10),
        )
        for action in actions:
            with self.assertRaises(EligibilityError):
                action()

    def test_accept_opens_the_job(self) -> None:
        accepted = self.app.deliveries.accept(self.driver.user_id, self.booking.id)

        self.assertTrue(accepted.accepted)
        self.assertEqual(accepted.status, "confirmed")
        contacts = self.app.booking.shared_contacts(self.driver.user_id, accepted.id)
        self.assertEqual(contacts.shipper_name, "Asha")
        self.assertIn("accepted", self._last_note(self.shipper))
        with self.assertRaises(EligibilityError):
            self.app.deliveries.reject(self.driver.user_id, accepted.id)

    def test_reject_cancels_and_reposts_the_shipment(self) -> None:
        self.app.deliveries.reject(self.driver.user_id, self.booking.id)

        self._assert_cancelled("rejected", "rejected")

    def test_no_response_in_time_cancels_and_reposts_the_shipment(self) -> None:
        self.now = NOW + timedelta(minutes=DRIVER_RESPONSE_MINUTES) - timedelta(seconds=1)
        self.app.booking.release_expired_holds()
        self.assertTrue(self.app.bookings.find_by_id(self.booking.id).awaiting_driver)

        self.now = NOW + timedelta(minutes=DRIVER_RESPONSE_MINUTES)
        with self.assertRaises(EligibilityError):
            self.app.deliveries.accept(self.driver.user_id, self.booking.id)

        self._assert_cancelled("expired", "did not respond")

    def test_accepted_delivery_does_not_expire(self) -> None:
        self.app.deliveries.accept(self.driver.user_id, self.booking.id)
        self.now = NOW + timedelta(minutes=DRIVER_RESPONSE_MINUTES + 1)

        self.app.booking.release_expired_holds()

        self.assertEqual(self.app.bookings.find_by_id(self.booking.id).status, "confirmed")

    def test_only_the_assigned_driver_can_answer(self) -> None:
        stranger = self.app.auth.register_driver(NewDriver("Other", "9555555555", PASSWORD))

        with self.assertRaises(ForbiddenError):
            self.app.deliveries.accept(stranger.user_id, self.booking.id)
        with self.assertRaises(ForbiddenError):
            self.app.deliveries.reject(stranger.user_id, self.booking.id)

    def test_web_shows_the_request_and_hides_private_details(self) -> None:
        api = Api(self.app)
        driver = self._token(api, "9444444444")
        shipper = self._token(api, "9111111111")
        provider = self._token(api, "9222222222")

        request = api.handle("/api/driver/requests", driver, {}).body["deliveries"][0]
        card = api.handle("/api/shipper/bookings", shipper, {}).body["bookings"][0]
        listed = api.handle("/api/provider/drivers", provider, {}).body["drivers"][0]
        counts = api.handle("/api/counts", driver, {}).body["counts"]

        self.assertEqual(request["shipment"]["pickup_location"], "Mumbai")
        self.assertNotIn("contacts", request)
        self.assertEqual(api.handle("/api/driver/jobs", driver, {}).body["jobs"], [])
        self.assertIsNone(card["contacts"])
        self.assertEqual(card["pickup_otp"], "")
        self.assertEqual(card["progress"], "confirmed")
        self.assertEqual(listed["current_jobs"][0]["id"], self.booking.id)
        self.assertEqual(counts["requests"], 1)

        reply = api.handle("/api/driver/reject", driver, {"booking_id": self.booking.id})
        history = api.handle("/api/driver/history", driver, {}).body["jobs"]
        self.assertEqual(reply.status, HTTPStatus.OK)
        self.assertEqual(history[0]["driver_response"], "rejected")

    def test_reading_alerts_clears_the_count(self) -> None:
        api = Api(self.app)
        driver = self._token(api, "9444444444")

        api.handle("/api/read-notifications", driver, {})

        self.assertEqual(api.handle("/api/counts", driver, {}).body["counts"]["alerts"], 0)

    def _assert_cancelled(self, response: str, wording: str) -> None:
        stored = self.app.bookings.find_by_id(self.booking.id)
        self.assertEqual(stored.status, "cancelled")
        self.assertEqual(stored.driver_response, response)
        self.assertEqual(self.app.shipment_repo.find_by_id(self.shipment.id).status, "posted")
        self.assertIn(wording, self._last_note(self.shipper))
        self.assertIn(wording, self._last_note(self.provider))

    def _last_note(self, session) -> str:
        return self.app.delays.notifications_for(session.user_id)[-1].message

    def _token(self, api: Api, phone: str) -> str:
        return api.handle("/api/login", "", {"phone": phone, "password": PASSWORD}).body["token"]

    def _prepare_vehicle_and_driver(self) -> None:
        fleet = self.app.fleet
        verification = self.app.verification
        owner = self.provider.user_id
        driver_id = self.driver.user_id
        invite = self.app.joins.invite(owner, "9444444444")
        self.app.joins.accept(driver_id, invite.id)
        licence = fleet.save_licence(driver_id, LicenceDetails("LIC-1", "HMV", FUTURE))
        verification.verify_licence(licence.id)
        fleet.add_vehicle(owner, NewVehicle("MH12AB1234", "closed", "5000"))
        for document_type in VEHICLE_DOCUMENT_TYPES:
            document = fleet.save_vehicle_document(
                owner,
                VehicleDocumentDetails("MH12AB1234", document_type, f"{document_type}-1", FUTURE),
            )
            verification.verify_vehicle_document(document.id)


if __name__ == "__main__":
    unittest.main()
