from cargomatch.errors import NotFoundError
from cargomatch.models.booking import RESPONSE_EXPIRED, RESPONSE_REJECTED, BookingOverview
from cargomatch.models.fleet import LicenceDetails
from cargomatch.models.user import DRIVER, Session
from cargomatch.services.validation import require_text
from cargomatch.web.fields import Fields
from cargomatch.web.routes import Route, done, routes_for
from cargomatch.web.views import (
    contacts_view,
    event_view,
    join_request_view,
    licence_view,
    overview_view,
    trip_view,
)


class DriverRoutes:
    def __init__(self, app) -> None:
        self._app = app

    def routes(self) -> dict[str, Route]:
        return routes_for(
            DRIVER,
            {
                "licence": self._licence,
                "save-licence": self._save_licence,
                "requests": self._requests,
                "accept-invite": self._accept_invite,
                "decline-invite": self._decline_invite,
                "accept": self._accept,
                "reject": self._reject,
                "trips": self._trips,
                "jobs": self._jobs,
                "history": self._history,
                "pickup": self._pickup,
                "delivery": self._delivery,
                "delay": self._delay,
            },
        )

    def _licence(self, session: Session, fields: Fields) -> dict:
        fleet = self._app.fleet
        employer = fleet.employer_of(session.user_id)
        try:
            licence = licence_view(fleet.driver_licence_for_self(session.user_id))
        except NotFoundError:
            licence = None
        return {"licence": licence, "employer": employer}

    def _save_licence(self, session: Session, fields: Fields) -> dict:
        licence = self._app.fleet.save_licence(
            session.user_id,
            LicenceDetails(
                fields.text("licence_number"),
                fields.text("licence_type"),
                fields.text("expiry_date"),
            ),
        )
        return done(f"Licence saved as {licence.status}")

    def _requests(self, session: Session, fields: Fields) -> dict:
        invites = self._app.joins.received(session.user_id)
        return {
            "invites": [join_request_view(invite) for invite in invites],
            "deliveries": [
                overview_view(overview)
                for overview in self._app.booking.bookings_for(session)
                if overview.booking.awaiting_driver
            ],
        }

    def _accept_invite(self, session: Session, fields: Fields) -> dict:
        self._app.joins.accept(session.user_id, fields.number("request_id"))
        return done("You joined the provider")

    def _decline_invite(self, session: Session, fields: Fields) -> dict:
        self._app.joins.decline(session.user_id, fields.number("request_id"))
        return done("Join request declined")

    def _accept(self, session: Session, fields: Fields) -> dict:
        booking_id = self._own_booking(session, fields)
        self._app.deliveries.accept(session.user_id, booking_id)
        return done("Delivery accepted")

    def _reject(self, session: Session, fields: Fields) -> dict:
        booking_id = self._own_booking(session, fields)
        self._app.deliveries.reject(session.user_id, booking_id)
        return done("Delivery rejected")

    def _trips(self, session: Session, fields: Fields) -> dict:
        trips = self._app.trips.driver_trips(session.user_id)
        return {"trips": [trip_view(trip) for trip in trips]}

    def _jobs(self, session: Session, fields: Fields) -> dict:
        bookings = self._app.booking
        trips = {trip.id: trip for trip in self._app.trips.driver_trips(session.user_id)}
        jobs = []
        for overview in bookings.bookings_for(session):
            booking = overview.booking
            if booking.status != "confirmed" or not booking.accepted:
                continue
            job = overview_view(overview)
            job["contacts"] = contacts_view(bookings.shared_contacts(session.user_id, booking.id))
            job["trip"] = trip_view(trips[booking.trip_id])
            jobs.append(job)
        return {"jobs": jobs}

    def _history(self, session: Session, fields: Fields) -> dict:
        overviews = self._app.booking.bookings_for(session)
        return {
            "jobs": [
                self._past_job(session, overview)
                for overview in reversed(overviews)
                if _is_past(overview)
            ]
        }

    def _past_job(self, session: Session, overview: BookingOverview) -> dict:
        job = overview_view(overview)
        events = self._app.tracking.history(session.user_id, overview.booking.id)
        job["events"] = [event_view(event) for event in events]
        return job

    def _pickup(self, session: Session, fields: Fields) -> dict:
        booking_id = self._own_booking(session, fields)
        otp = require_text(fields.text("otp"), "Pickup OTP")
        self._app.tracking.confirm_pickup(session.user_id, booking_id, otp)
        return done("Pickup recorded")

    def _delivery(self, session: Session, fields: Fields) -> dict:
        booking_id = self._own_booking(session, fields)
        otp = require_text(fields.text("otp"), "Delivery OTP")
        self._app.tracking.confirm_delivery(session.user_id, booking_id, otp)
        return done("Delivery recorded")

    def _delay(self, session: Session, fields: Fields) -> dict:
        trip = self._app.trips.assigned_trip(session.user_id, fields.number("trip_id"))
        updated = self._app.delays.report_delay(
            session.user_id,
            trip.id,
            fields.number("delay_minutes"),
        )
        return done(f"Trip {updated.id} delay is now {updated.delay_minutes} minutes")

    def _own_booking(self, session: Session, fields: Fields) -> int:
        booking_id = fields.number("booking_id")
        self._app.booking.ensure_party(session.user_id, booking_id)
        return booking_id


def _is_past(overview: BookingOverview) -> bool:
    booking = overview.booking
    if booking.status == "completed":
        return True
    return booking.driver_response in {RESPONSE_REJECTED, RESPONSE_EXPIRED}
