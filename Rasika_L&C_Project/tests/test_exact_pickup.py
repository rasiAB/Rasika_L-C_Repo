import unittest
from datetime import date, datetime, timedelta

from cargomatch.errors import EligibilityError, ValidationError
from cargomatch.models.fleet import (
    VEHICLE_DOCUMENT_TYPES,
    LicenceDetails,
    NewDriver,
    NewVehicle,
    VehicleDocumentDetails,
)
from cargomatch.models.pricing import EXACT, STANDARD, PickupRequest
from cargomatch.models.shipment import NewShipment
from cargomatch.models.trip import NewTrip
from cargomatch.models.user import NewProvider, NewShipper
from cargomatch.services.pricing import with_exact_time_surcharge
from cargomatch.services.travel import travel_minutes
from cargomatch.web.api import Api
from config import BUFFER_MINUTES
from tests.drivers import accept_delivery, add_linked_driver, save_driver_licence
from tests.test_web_api import _build_app

FUTURE = (date.today() + timedelta(days=365)).isoformat()


def _at(clock: str) -> datetime:
    return datetime.strptime(f"2026-12-28 {clock}", "%Y-%m-%d %H:%M").astimezone()


def _exact(clock: str) -> PickupRequest:
    return PickupRequest(EXACT, f"2026-12-28 {clock}")


class ExactPickupTest(unittest.TestCase):
    def setUp(self) -> None:
        self.app = _build_app()
        self.shipper = self.app.auth.register_shipper(
            NewShipper("Asha", "Asha Co", "9111111111", "secret1")
        )
        self.provider = self.app.auth.register_provider(
            NewProvider("Ravi", "Ravi Co", "9222222222", "secret1")
        )
        self._add_ready_fleet()
        self.trip = self.app.trips.post_trip(
            self.provider.user_id,
            NewTrip("MH12AB1234", "9444444444", "Pune", "Mumbai", "2026-12-28 12:00", "30"),
        )
        self.shipment = self._post_shipment()

    def test_standard_keeps_the_buffer_and_normal_price(self) -> None:
        match, choices = self._offer()

        self.assertEqual(choices.standard.pickup_time, _at("12:45"))
        self.assertEqual(choices.standard.price.total, match.estimated_cost)
        self.assertIsNone(choices.exact)

    def test_exact_time_is_offered_before_standard_with_a_surcharge(self) -> None:
        match, choices = self._offer("2026-12-28 12:35")

        self.assertEqual(choices.exact.pickup_time, _at("12:35"))
        self.assertEqual(choices.exact.price, with_exact_time_surcharge(match.price))
        self.assertIn("no delay buffer", choices.exact_note)

    def test_exact_time_equal_to_the_unbuffered_arrival_is_allowed(self) -> None:
        _, choices = self._offer("2026-12-28 12:30")

        self.assertIsNotNone(choices.exact)

    def test_unreachable_exact_time_is_explained(self) -> None:
        _, choices = self._offer("2026-12-28 12:20")

        self.assertIsNone(choices.exact)
        self.assertIn("not reachable", choices.exact_note)

    def test_exact_time_is_not_offered_when_standard_covers_it(self) -> None:
        _, choices = self._offer("2026-12-28 12:45")

        self.assertIsNone(choices.exact)
        self.assertIn("already covers", choices.exact_note)

    def test_preferred_time_must_be_inside_the_window(self) -> None:
        for value in ("2026-12-28 11:59", "2026-12-28 16:01"):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    self._offer(value)

    def test_exact_arrival_includes_travel_with_traffic(self) -> None:
        shipment = self._post_shipment(pickup_location="Mumbai Outskirts")
        match, _ = self.app.matching.offers_for_shipment(shipment.id)[0]
        travel = travel_minutes("Mumbai", "Mumbai Outskirts", _at("12:30"))

        self.assertEqual(match.unbuffered_reach_time, _at("12:30") + timedelta(minutes=travel))
        self.assertEqual(
            match.reach_time - match.unbuffered_reach_time,
            timedelta(minutes=BUFFER_MINUTES),
        )

    def test_hold_and_confirm_save_the_chosen_option(self) -> None:
        match, _ = self._offer()
        held = self._hold(_exact("12:35"))
        confirmed = self.app.booking.confirm(self.shipper.user_id, held.id)

        self.assertEqual(confirmed.pickup_option, EXACT)
        self.assertEqual(confirmed.earliest_pickup, _at("12:35"))
        self.assertEqual(confirmed.estimated_cost, with_exact_time_surcharge(match.price).total)
        events = self.app.tracking.history(self.shipper.user_id, confirmed.id)
        self.assertIn("Exact time pickup at 2026-12-28 12:35", events[0].detail)
        notes = self.app.delays.notifications_for(self.trip.driver_id)
        self.assertIn(str(confirmed.estimated_cost), notes[0].message)

    def test_default_hold_is_standard(self) -> None:
        held = self.app.booking.hold(self.shipper.user_id, self.shipment.id, self.trip.id)

        self.assertEqual(held.pickup_option, STANDARD)
        self.assertEqual(held.earliest_pickup, _at("12:45"))

    def test_hold_refuses_an_unavailable_exact_time(self) -> None:
        with self.assertRaises(EligibilityError):
            self._hold(_exact("12:10"))
        with self.assertRaises(ValidationError):
            self._hold(PickupRequest(EXACT, ""))
        with self.assertRaises(ValidationError):
            self._hold(PickupRequest("later", ""))

    def test_confirm_refuses_an_exact_time_missed_during_the_hold(self) -> None:
        other = self._post_shipment(goods="Tiles")
        booking = self.app.booking
        companion = booking.hold(self.shipper.user_id, other.id, self.trip.id)
        booking.confirm(self.shipper.user_id, companion.id)
        accept_delivery(self.app.bookings, companion.id)
        held = self._hold(_exact("12:35"))
        self._delay(10)

        with self.assertRaises(EligibilityError):
            self.app.booking.confirm(self.shipper.user_id, held.id)
        self.assertEqual(self.app.bookings.find_by_id(held.id).status, "held")

    def test_small_delay_keeps_the_exact_time(self) -> None:
        booking = self._confirm(_exact("12:40"))

        self._delay(5)

        stored = self.app.bookings.find_by_id(booking.id)
        self.assertEqual(stored.earliest_pickup, _at("12:40"))
        self.assertIn("still holds", self._last_note())

    def test_delay_moves_a_missed_exact_time_without_buffer(self) -> None:
        booking = self._confirm(_exact("12:35"))

        self._delay(20)

        stored = self.app.bookings.find_by_id(booking.id)
        self.assertEqual(stored.earliest_pickup, _at("12:50"))
        self.assertEqual(stored.pickup_option, EXACT)
        self.assertEqual(stored.estimated_cost, booking.estimated_cost)
        self.assertIn("moves to 2026-12-28 12:50", self._last_note())

    def test_delay_past_the_window_names_the_exact_booking(self) -> None:
        self._confirm(_exact("12:35"))

        self._delay(300)

        self.assertIn("can no longer make the pickup window", self._last_note())
        self.assertIn("Exact time pickup", self._last_note())

    def test_web_flow_books_exact_time_and_hides_otps_from_the_driver(self) -> None:
        api = Api(self.app)
        shipper = self._token(api, "9111111111")
        driver = self._token(api, "9444444444")
        body = {"shipment_id": self.shipment.id, "preferred_pickup": "2026-12-28T12:35"}

        offer = api.handle("/api/shipper/matches", shipper, body).body["matches"][0]
        held = api.handle(
            "/api/shipper/hold",
            shipper,
            {**body, "trip_id": self.trip.id, "pickup_option": EXACT},
        ).body["booking"]
        api.handle("/api/shipper/confirm", shipper, {"booking_id": held["id"]})
        api.handle("/api/driver/accept", driver, {"booking_id": held["id"]})
        card = api.handle("/api/shipper/bookings", shipper, {}).body["bookings"][0]
        job = api.handle("/api/driver/jobs", driver, {}).body["jobs"][0]

        self.assertEqual(offer["driver_name"], "Suresh")
        self.assertEqual(held["estimated_cost"], offer["exact"]["price"]["total"])
        self.assertEqual(len(card["pickup_otp"]), 4)
        self.assertEqual(job["contacts"]["shipper_name"], "Asha")
        self.assertNotIn("otp", " ".join(job))
        self.assertNotIn("otp", " ".join(job["contacts"]))

    def _offer(self, preferred: str = ""):
        return self.app.matching.offers_for_shipment(self.shipment.id, preferred)[0]

    def _hold(self, pickup: PickupRequest):
        return self.app.booking.hold(self.shipper.user_id, self.shipment.id, self.trip.id, pickup)

    def _confirm(self, pickup: PickupRequest):
        confirmed = self.app.booking.confirm(self.shipper.user_id, self._hold(pickup).id)
        return accept_delivery(self.app.bookings, confirmed.id)

    def _delay(self, minutes: int) -> None:
        self.app.delays.report_delay(self.trip.driver_id, self.trip.id, minutes)

    def _last_note(self) -> str:
        return self.app.delays.notifications_for(self.shipper.user_id)[-1].message

    def _token(self, api: Api, phone: str) -> str:
        reply = api.handle("/api/login", "", {"phone": phone, "password": "secret1"})
        return reply.body["token"]

    def _post_shipment(self, **overrides: str):
        values = {
            "goods": "Cotton",
            "weight_kg": "1000",
            "handling_type": "general",
            "pickup_location": "Mumbai",
            "drop_location": "Pune",
            "pickup_window_start": "2026-12-28 12:00",
            "pickup_window_end": "2026-12-28 16:00",
        }
        values.update(overrides)
        return self.app.shipments.post_shipment(self.shipper.user_id, NewShipment(**values))

    def _add_ready_fleet(self) -> None:
        fleet = self.app.fleet
        owner = self.provider.user_id
        fleet.add_vehicle(owner, NewVehicle("MH12AB1234", "closed", "5000"))
        add_linked_driver(fleet, owner, NewDriver("Suresh", "9444444444", "secret1"))
        for document_type in VEHICLE_DOCUMENT_TYPES:
            document = fleet.save_vehicle_document(
                owner,
                VehicleDocumentDetails("MH12AB1234", document_type, f"{document_type}-1", FUTURE),
            )
            self.app.verification.verify_vehicle_document(document.id)
        licence = save_driver_licence(fleet, "9444444444", LicenceDetails("LIC-1", "HMV", FUTURE))
        self.app.verification.verify_licence(licence.id)


if __name__ == "__main__":
    unittest.main()
