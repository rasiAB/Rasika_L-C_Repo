import logging
from collections.abc import Callable
from datetime import datetime

from cargomatch.errors import EligibilityError, ForbiddenError
from cargomatch.models.booking import (
    RESPONSE_ACCEPTED,
    RESPONSE_EXPIRED,
    RESPONSE_REJECTED,
    Booking,
)
from cargomatch.models.notification import Notification
from cargomatch.models.tracking import TripEvent
from cargomatch.models.trip import Trip
from cargomatch.repositories.booking_repository import BookingRepository
from cargomatch.repositories.event_repository import EventRepository
from cargomatch.repositories.notification_repository import NotificationRepository
from cargomatch.repositories.shipment_repository import ShipmentRepository
from cargomatch.repositories.trip_repository import TripRepository

logger = logging.getLogger(__name__)


class DeliveryService:
    def __init__(
        self,
        trips: TripRepository,
        shipments: ShipmentRepository,
        bookings: BookingRepository,
        events: EventRepository,
        notifications: NotificationRepository,
        clock: Callable[[], datetime],
    ) -> None:
        self._trips = trips
        self._shipments = shipments
        self._bookings = bookings
        self._events = events
        self._notifications = notifications
        self._clock = clock

    def accept(self, driver_id: int, booking_id: int) -> Booking:
        booking, trip = self._open_request(driver_id, booking_id)
        accepted = self._bookings.respond(booking.id, RESPONSE_ACCEPTED, "confirmed")
        self._events.save(
            TripEvent(0, trip.id, booking.id, "accepted", "Driver accepted the delivery")
        )
        shipment = self._shipments.find_by_id(booking.shipment_id)
        message = f"The driver accepted booking {booking.id}."
        self._notify(shipment.shipper_id, message)
        self._notify(trip.provider_id, message)
        logger.info("Driver %s accepted booking %s", driver_id, booking.id)
        return accepted

    def reject(self, driver_id: int, booking_id: int) -> Booking:
        booking, trip = self._open_request(driver_id, booking_id)
        return self._cancel(booking, trip, RESPONSE_REJECTED, "The driver rejected")

    def expire_overdue(self) -> None:
        for booking in self._bookings.list_overdue_responses(self._clock()):
            trip = self._trips.find_by_id(booking.trip_id)
            self._cancel(booking, trip, RESPONSE_EXPIRED, "The driver did not respond to")

    def _open_request(self, driver_id: int, booking_id: int) -> tuple[Booking, Trip]:
        self.expire_overdue()
        booking = self._bookings.find_by_id(booking_id)
        trip = self._trips.find_by_id(booking.trip_id)
        if trip.driver_id != driver_id:
            raise ForbiddenError("Only the assigned driver can answer this request")
        if not booking.awaiting_driver:
            raise EligibilityError("This delivery request is no longer open")
        return booking, trip

    def _cancel(self, booking: Booking, trip: Trip, response: str, reason: str) -> Booking:
        shipment = self._shipments.find_by_id(booking.shipment_id)
        try:
            cancelled = self._bookings.respond(booking.id, response, "cancelled", commit=False)
            self._shipments.update_status(shipment.id, "posted", commit=False)
            self._events.save(
                TripEvent(0, trip.id, booking.id, response, f"{reason} the delivery"),
                commit=False,
            )
            self._bookings.commit()
        except Exception:
            self._bookings.rollback()
            raise
        if trip.status == "in_progress" and not self._bookings.list_active_for_trip(trip.id):
            self._trips.update_status(trip.id, "completed")
        self._notify(
            shipment.shipper_id,
            f"{reason} booking {booking.id}. {shipment.goods} is posted again.",
        )
        self._notify(trip.provider_id, f"{reason} booking {booking.id} on trip {trip.id}.")
        logger.info("Booking %s cancelled: driver response %s", booking.id, response)
        return cancelled

    def _notify(self, user_id: int, message: str) -> None:
        self._notifications.save(Notification(id=0, user_id=user_id, message=message))


def ensure_accepted(booking: Booking) -> None:
    if not booking.accepted:
        raise EligibilityError("This is available after the driver accepts the delivery")
