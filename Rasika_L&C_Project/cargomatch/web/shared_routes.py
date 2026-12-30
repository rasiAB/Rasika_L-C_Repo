from cargomatch.errors import DuplicateError, EligibilityError
from cargomatch.models.fleet import LICENCE_TYPES, VEHICLE_DOCUMENT_TYPES, VEHICLE_TYPES
from cargomatch.models.shipment import HANDLING_TYPES
from cargomatch.models.user import ADMIN, DRIVER, PROVIDER, SHIPPER, Session
from cargomatch.web.fields import Fields
from cargomatch.web.routes import Route, done
from cargomatch.web.views import (
    contacts_view,
    event_view,
    notification_view,
    overview_view,
    user_view,
)
from config import (
    BUFFER_MINUTES,
    DRIVER_RESPONSE_MINUTES,
    EXACT_TIME_SURCHARGE_PERCENT,
    LOCATIONS,
)

_EVERYONE = (SHIPPER, PROVIDER, DRIVER, ADMIN)
_PARTIES = (SHIPPER, PROVIDER, DRIVER)


class SharedRoutes:
    def __init__(self, app) -> None:
        self._app = app

    def routes(self) -> dict[str, Route]:
        return {
            "/api/session": Route(_EVERYONE, self._session),
            "/api/options": Route(_EVERYONE, self._options),
            "/api/bookings": Route(_PARTIES, self._bookings),
            "/api/contacts": Route(_PARTIES, self._contacts),
            "/api/tracking": Route((SHIPPER, DRIVER), self._tracking),
            "/api/notifications": Route(_PARTIES, self._notifications),
            "/api/read-notifications": Route(_PARTIES, self._read_notifications),
            "/api/counts": Route(_EVERYONE, self._counts),
            "/api/rate": Route((SHIPPER, PROVIDER), self._rate),
        }

    def _session(self, session: Session, fields: Fields) -> dict:
        return {"user": user_view(session)}

    def _options(self, session: Session, fields: Fields) -> dict:
        return {
            "locations": [location.name for location in LOCATIONS],
            "handling_types": list(HANDLING_TYPES),
            "vehicle_types": list(VEHICLE_TYPES),
            "document_types": list(VEHICLE_DOCUMENT_TYPES),
            "licence_types": list(LICENCE_TYPES),
            "buffer_minutes": BUFFER_MINUTES,
            "exact_time_surcharge_percent": EXACT_TIME_SURCHARGE_PERCENT,
            "driver_response_minutes": DRIVER_RESPONSE_MINUTES,
        }

    def _bookings(self, session: Session, fields: Fields) -> dict:
        overviews = self._app.booking.bookings_for(session)
        return {"bookings": [overview_view(overview) for overview in overviews]}

    def _contacts(self, session: Session, fields: Fields) -> dict:
        booking_id = self._own_booking(session, fields)
        contacts = self._app.booking.shared_contacts(session.user_id, booking_id)
        return {"contacts": contacts_view(contacts)}

    def _tracking(self, session: Session, fields: Fields) -> dict:
        booking_id = self._own_booking(session, fields)
        events = self._app.tracking.history(session.user_id, booking_id)
        return {"events": [event_view(event) for event in events]}

    def _notifications(self, session: Session, fields: Fields) -> dict:
        self._app.booking.release_expired_holds()
        notes = self._app.delays.notifications_for(session.user_id)
        return {"notifications": [notification_view(note) for note in reversed(notes)]}

    def _read_notifications(self, session: Session, fields: Fields) -> dict:
        self._app.delays.mark_all_read(session.user_id)
        return {"message": ""}

    def _counts(self, session: Session, fields: Fields) -> dict:
        counters = {
            SHIPPER: self._shipper_counts,
            PROVIDER: self._provider_counts,
            DRIVER: self._driver_counts,
            ADMIN: self._admin_counts,
        }
        return {"counts": counters[session.role](session)}

    def _shipper_counts(self, session: Session) -> dict:
        bookings = [item.booking for item in self._app.booking.bookings_for(session)]
        shipments = self._app.shipments.list_shipments(session.user_id)
        waiting = sum(1 for shipment in shipments if shipment.status == "posted")
        active = sum(1 for booking in bookings if booking.status in {"held", "confirmed"})
        return {
            "bookings": waiting + active,
            "alerts": self._app.delays.unread_count(session.user_id),
        }

    def _provider_counts(self, session: Session) -> dict:
        user_id = session.user_id
        bookings = [item.booking for item in self._app.booking.bookings_for(session)]
        trips = self._app.trips.list_trips(user_id)
        return {
            "vehicles": len(self._app.fleet.list_vehicles(user_id)),
            "drivers": len(self._app.fleet.list_drivers(user_id)),
            "trips": sum(1 for trip in trips if trip.status != "completed"),
            "bookings": sum(1 for booking in bookings if booking.status == "confirmed"),
            "alerts": self._app.delays.unread_count(user_id),
        }

    def _driver_counts(self, session: Session) -> dict:
        user_id = session.user_id
        bookings = [item.booking for item in self._app.booking.bookings_for(session)]
        deliveries = sum(1 for booking in bookings if booking.awaiting_driver)
        return {
            "requests": deliveries + len(self._app.joins.received(user_id)),
            "jobs": sum(
                1 for booking in bookings if booking.status == "confirmed" and booking.accepted
            ),
            "alerts": self._app.delays.unread_count(user_id),
        }

    def _admin_counts(self, session: Session) -> dict:
        verification = self._app.verification
        return {
            "documents": len(verification.pending_vehicle_documents()),
            "licences": len(verification.pending_licences()),
        }

    def _rate(self, session: Session, fields: Fields) -> dict:
        booking_id = self._own_booking(session, fields)
        score = fields.number("score")
        try:
            rating = self._app.ratings.rate(session.user_id, booking_id, score)
        except DuplicateError as error:
            raise EligibilityError("You have already rated this booking") from error
        return done(f"Rating {rating.score} saved")

    def _own_booking(self, session: Session, fields: Fields) -> int:
        booking_id = fields.number("booking_id")
        self._app.booking.ensure_party(session.user_id, booking_id)
        return booking_id
