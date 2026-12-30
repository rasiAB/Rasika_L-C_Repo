import logging

from cargomatch.errors import EligibilityError, ForbiddenError
from cargomatch.models.booking import Booking
from cargomatch.models.tracking import TripEvent
from cargomatch.repositories.booking_repository import BookingRepository
from cargomatch.repositories.event_repository import EventRepository
from cargomatch.repositories.shipment_repository import ShipmentRepository
from cargomatch.repositories.trip_repository import TripRepository
from cargomatch.services.delivery_service import ensure_accepted

logger = logging.getLogger(__name__)


class TrackingService:
    def __init__(
        self,
        trips: TripRepository,
        shipments: ShipmentRepository,
        bookings: BookingRepository,
        events: EventRepository,
    ) -> None:
        self._trips = trips
        self._shipments = shipments
        self._bookings = bookings
        self._events = events

    def otps_for_shipper(self, shipper_id: int, booking_id: int) -> tuple[str, str]:
        booking = self._confirmed_booking(booking_id)
        shipment = self._shipments.find_by_id(booking.shipment_id)
        if shipment.shipper_id != shipper_id:
            raise ForbiddenError("Only the shipper can view these OTPs")
        ensure_accepted(booking)
        return booking.pickup_otp, booking.delivery_otp

    def confirm_pickup(self, driver_id: int, booking_id: int, otp: str) -> Booking:
        booking = self._driver_booking(driver_id, booking_id)
        shipment = self._shipments.find_by_id(booking.shipment_id)
        if booking.status != "confirmed" or shipment.status != "booked":
            raise EligibilityError("Pickup OTP can be entered only for a booked shipment")
        ensure_accepted(booking)
        if otp != booking.pickup_otp:
            raise EligibilityError("Pickup OTP is incorrect")
        self._shipments.update_status(shipment.id, "picked_up")
        self._trips.update_status(booking.trip_id, "in_progress")
        self._events.save(
            TripEvent(0, booking.trip_id, booking.id, "picked_up", "Pickup OTP accepted")
        )
        logger.info("Pickup recorded for booking %s", booking.id)
        return booking

    def confirm_delivery(self, driver_id: int, booking_id: int, otp: str) -> Booking:
        booking = self._driver_booking(driver_id, booking_id)
        shipment = self._shipments.find_by_id(booking.shipment_id)
        if booking.status != "confirmed" or shipment.status != "picked_up":
            raise EligibilityError("Delivery OTP can be entered only after pickup")
        if otp != booking.delivery_otp:
            raise EligibilityError("Delivery OTP is incorrect")
        self._shipments.update_status(shipment.id, "delivered")
        completed = self._bookings.update_status(booking.id, "completed")
        self._events.save(
            TripEvent(
                0,
                booking.trip_id,
                booking.id,
                "delivered",
                "Delivery OTP accepted",
            )
        )
        if not self._bookings.list_active_for_trip(booking.trip_id):
            self._trips.update_status(booking.trip_id, "completed")
        logger.info("Delivery recorded for booking %s", booking.id)
        return completed

    def history(self, user_id: int, booking_id: int) -> list[TripEvent]:
        booking = self._bookings.find_by_id(booking_id)
        shipment = self._shipments.find_by_id(booking.shipment_id)
        trip = self._trips.find_by_id(booking.trip_id)
        allowed = {shipment.shipper_id, trip.driver_id, trip.provider_id}
        if user_id not in allowed:
            raise ForbiddenError("Tracking history is shared only with the booking parties")
        return self._events.list_for_booking(booking_id)

    def _confirmed_booking(self, booking_id: int) -> Booking:
        booking = self._bookings.find_by_id(booking_id)
        if booking.status not in {"confirmed", "completed"}:
            raise EligibilityError("OTPs are available only after confirmation")
        return booking

    def _driver_booking(self, driver_id: int, booking_id: int) -> Booking:
        booking = self._bookings.find_by_id(booking_id)
        trip = self._trips.find_by_id(booking.trip_id)
        if trip.driver_id != driver_id:
            raise ForbiddenError("Only the assigned driver can update this booking")
        return booking
