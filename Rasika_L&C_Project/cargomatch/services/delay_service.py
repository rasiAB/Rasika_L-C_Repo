import logging

from cargomatch.errors import EligibilityError, ForbiddenError, ValidationError
from cargomatch.formatting import moment_label
from cargomatch.models.booking import Booking, Match
from cargomatch.models.notification import Notification
from cargomatch.models.pricing import EXACT
from cargomatch.models.trip import Trip
from cargomatch.repositories.booking_repository import BookingRepository
from cargomatch.repositories.fleet_repository import FleetRepository
from cargomatch.repositories.notification_repository import NotificationRepository
from cargomatch.repositories.shipment_repository import ShipmentRepository
from cargomatch.repositories.trip_repository import TripRepository
from cargomatch.services.matching_service import MatchingService
from cargomatch.services.pickup import booking_summary

logger = logging.getLogger(__name__)


class DelayService:
    def __init__(
        self,
        trips: TripRepository,
        shipments: ShipmentRepository,
        bookings: BookingRepository,
        fleet: FleetRepository,
        matching: MatchingService,
        notifications: NotificationRepository,
    ) -> None:
        self._trips = trips
        self._shipments = shipments
        self._bookings = bookings
        self._fleet = fleet
        self._matching = matching
        self._notifications = notifications

    def report_delay(self, driver_id: int, trip_id: int, delay_minutes: int) -> Trip:
        if delay_minutes <= 0:
            raise ValidationError("Delay minutes must be above zero")
        trip = self._trips.find_by_id(trip_id)
        if trip.driver_id != driver_id:
            raise ForbiddenError("Only the assigned driver can report a delay")
        self._ensure_has_accepted_job(trip.id)
        trip = self._trips.add_delay(trip_id, delay_minutes)
        for booking in self._bookings.list_active_for_trip(trip.id):
            self._handle_booking(trip, booking)
        logger.info("Recorded %s minute delay on trip %s", delay_minutes, trip.id)
        return trip

    def notifications_for(self, user_id: int) -> list[Notification]:
        return self._notifications.list_for_user(user_id)

    def unread_count(self, user_id: int) -> int:
        return sum(1 for note in self.notifications_for(user_id) if not note.is_read)

    def mark_all_read(self, user_id: int) -> None:
        for note in self.notifications_for(user_id):
            if not note.is_read:
                self._notifications.mark_read(note.id)

    def _ensure_has_accepted_job(self, trip_id: int) -> None:
        active = self._bookings.list_active_for_trip(trip_id)
        if not any(booking.status == "confirmed" and booking.accepted for booking in active):
            raise EligibilityError("Accept a delivery on this trip before reporting a delay")

    def _handle_booking(self, trip: Trip, booking: Booking) -> None:
        shipment = self._shipments.find_by_id(booking.shipment_id)
        exact = booking.pickup_option == EXACT
        match = self._matching.trip_matches_shipment(trip.id, shipment.id, buffered=not exact)
        if match is not None and exact:
            self._notify(shipment.shipper_id, self._exact_delay(trip, booking, match))
            return
        if match is not None:
            self._bookings.update_earliest_pickup(booking.id, match.earliest_pickup)
            self._notify(
                shipment.shipper_id,
                (
                    f"Trip {trip.id} is delayed. New earliest pickup is "
                    f"{moment_label(match.earliest_pickup)}. "
                    f"Standard price stays {booking.estimated_cost}."
                ),
            )
            return
        backup = self._backup_registration(trip.id, shipment.id)
        message = (
            f"Trip {trip.id} can no longer make the pickup window for "
            f"shipment {shipment.id} ({booking_summary(booking)})."
        )
        if backup:
            message += f" Next ranked truck: {backup}."
        self._notify(shipment.shipper_id, message)
        other_load = self._other_waiting_load(trip.id, shipment.id)
        if other_load:
            self._notify(
                trip.provider_id,
                (
                    f"Trip {trip.id} missed shipment {shipment.id}. "
                    f"Another waiting load is shipment {other_load}."
                ),
            )

    def _exact_delay(self, trip: Trip, booking: Booking, match: Match) -> str:
        booked = moment_label(booking.earliest_pickup)
        price = f"Exact time price stays {booking.estimated_cost}."
        if match.unbuffered_reach_time <= booking.earliest_pickup:
            return f"Trip {trip.id} is delayed. Exact pickup at {booked} still holds. {price}"
        if booking.status == "held":
            return (
                f"Trip {trip.id} is delayed. Held exact pickup at {booked} "
                f"is no longer reachable."
            )
        later = match.unbuffered_reach_time
        self._bookings.update_earliest_pickup(booking.id, later)
        return (
            f"Trip {trip.id} is delayed. Exact pickup at {booked} has no delay buffer "
            f"and moves to {moment_label(later)}. {price}"
        )

    def _backup_registration(self, trip_id: int, shipment_id: int) -> str:
        for trip in self._trips.list_open():
            if trip.id == trip_id:
                continue
            match = self._matching.trip_matches_shipment(trip.id, shipment_id)
            if match is not None:
                return match.registration_number
        return ""

    def _other_waiting_load(self, trip_id: int, missed_shipment_id: int) -> int | None:
        for match in self._matching.return_loads_for_trip(trip_id):
            if match.shipment_id != missed_shipment_id:
                return match.shipment_id
        return None

    def _notify(self, user_id: int, message: str) -> None:
        self._notifications.save(Notification(id=0, user_id=user_id, message=message))
