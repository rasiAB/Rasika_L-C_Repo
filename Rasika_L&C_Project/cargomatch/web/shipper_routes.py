from cargomatch.models.booking import BookingOverview
from cargomatch.models.pricing import STANDARD, PickupRequest
from cargomatch.models.shipment import NewShipment, Shipment
from cargomatch.models.user import SHIPPER, Session
from cargomatch.services.pickup import booking_summary
from cargomatch.web.fields import Fields
from cargomatch.web.routes import Route, done, routes_for
from cargomatch.web.views import (
    booking_view,
    contacts_view,
    event_view,
    moment,
    offer_view,
    overview_view,
    shipment_view,
)


class ShipperRoutes:
    def __init__(self, app) -> None:
        self._app = app

    def routes(self) -> dict[str, Route]:
        return routes_for(
            SHIPPER,
            {
                "shipments": self._shipments,
                "post-shipment": self._post_shipment,
                "matches": self._matches,
                "hold": self._hold,
                "confirm": self._confirm,
                "otps": self._otps,
                "bookings": self._bookings,
            },
        )

    def _shipments(self, session: Session, fields: Fields) -> dict:
        self._app.booking.release_expired_holds()
        shipments = self._app.shipments.list_shipments(session.user_id)
        return {"shipments": [shipment_view(shipment) for shipment in shipments]}

    def _post_shipment(self, session: Session, fields: Fields) -> dict:
        saved = self._app.shipments.post_shipment(
            session.user_id,
            NewShipment(
                goods=fields.text("goods"),
                weight_kg=fields.text("weight_kg"),
                handling_type=fields.text("handling_type"),
                pickup_location=fields.text("pickup_location"),
                drop_location=fields.text("drop_location"),
                pickup_window_start=fields.moment("pickup_window_start"),
                pickup_window_end=fields.moment("pickup_window_end"),
            ),
            fields.moment("preferred_pickup"),
        )
        return done(f"Shipment {saved.id} posted", shipment=shipment_view(saved))

    def _matches(self, session: Session, fields: Fields) -> dict:
        shipment = self._own_shipment(session, fields)
        offers = self._app.matching.offers_for_shipment(
            shipment.id,
            fields.moment("preferred_pickup"),
        )
        return {
            "shipment": shipment_view(shipment),
            "matches": [offer_view(match, choices, shipment) for match, choices in offers],
        }

    def _hold(self, session: Session, fields: Fields) -> dict:
        shipment = self._own_shipment(session, fields)
        pickup = PickupRequest(
            kind=fields.text("pickup_option") or STANDARD,
            exact_time=fields.moment("preferred_pickup"),
        )
        booking = self._app.booking.hold(
            session.user_id,
            shipment.id,
            fields.number("trip_id"),
            pickup,
        )
        until = moment(booking.hold_expires_at)
        return done(
            f"Booking {booking.id} held until {until}. Confirm it before then.",
            booking=booking_view(booking),
        )

    def _confirm(self, session: Session, fields: Fields) -> dict:
        booking_id = self._own_booking(session, fields)
        booking = self._app.booking.confirm(session.user_id, booking_id)
        return done(
            f"Booking {booking.id} confirmed. {booking_summary(booking)}",
            booking=booking_view(booking),
        )

    def _bookings(self, session: Session, fields: Fields) -> dict:
        overviews = self._app.booking.bookings_for(session)
        waiting = [
            shipment_view(shipment)
            for shipment in self._app.shipments.list_shipments(session.user_id)
            if shipment.status == "posted"
        ]
        return {
            "waiting": waiting[::-1],
            "bookings": [
                self._card(session, overview)
                for overview in reversed(overviews)
                if overview.booking.status != "cancelled"
            ],
        }

    def _card(self, session: Session, overview: BookingOverview) -> dict:
        card = overview_view(overview)
        booking = overview.booking
        user_id = session.user_id
        card.update(contacts=None, pickup_otp="", delivery_otp="", events=[], rating=None)
        if booking.status == "confirmed" and booking.accepted:
            card["contacts"] = contacts_view(self._app.booking.shared_contacts(user_id, booking.id))
            card["pickup_otp"], card["delivery_otp"] = self._app.tracking.otps_for_shipper(
                user_id,
                booking.id,
            )
        if booking.status in {"confirmed", "completed"}:
            events = self._app.tracking.history(user_id, booking.id)
            card["events"] = [event_view(event) for event in events]
        if booking.status == "completed":
            card["rating"] = self._app.ratings.score_given(user_id, booking.id)
        return card

    def _otps(self, session: Session, fields: Fields) -> dict:
        booking_id = self._own_booking(session, fields)
        pickup_otp, delivery_otp = self._app.tracking.otps_for_shipper(
            session.user_id,
            booking_id,
        )
        return {"pickup_otp": pickup_otp, "delivery_otp": delivery_otp}

    def _own_shipment(self, session: Session, fields: Fields) -> Shipment:
        return self._app.shipments.owned_shipment(
            session.user_id,
            fields.number("shipment_id"),
        )

    def _own_booking(self, session: Session, fields: Fields) -> int:
        booking_id = fields.number("booking_id")
        self._app.booking.ensure_party(session.user_id, booking_id)
        return booking_id
