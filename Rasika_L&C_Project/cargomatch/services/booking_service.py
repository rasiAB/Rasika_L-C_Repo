import logging
import secrets
from collections.abc import Callable
from datetime import datetime, timedelta
from decimal import Decimal

from cargomatch.errors import EligibilityError, ForbiddenError
from cargomatch.formatting import moment_label
from cargomatch.models.booking import Booking, BookingOverview, Match, SharedContacts
from cargomatch.models.notification import Notification
from cargomatch.models.pricing import EXACT, PickupRequest
from cargomatch.models.tracking import TripEvent
from cargomatch.models.trip import Trip
from cargomatch.models.user import DRIVER, PROVIDER, SHIPPER, Session
from cargomatch.repositories.booking_repository import BookingRepository
from cargomatch.repositories.event_repository import EventRepository
from cargomatch.repositories.fleet_repository import FleetRepository
from cargomatch.repositories.notification_repository import NotificationRepository
from cargomatch.repositories.shipment_repository import ShipmentRepository
from cargomatch.repositories.trip_repository import TripRepository
from cargomatch.repositories.user_repository import UserRepository
from cargomatch.services.delivery_service import ensure_accepted
from cargomatch.services.hold_service import HoldService
from cargomatch.services.matching_service import MatchingService
from cargomatch.services.pickup import booking_summary, chosen_option, ensure_still_possible
from config import DRIVER_RESPONSE_MINUTES, HOLD_MINUTES

logger = logging.getLogger(__name__)


class BookingService:
    def __init__(
        self,
        users: UserRepository,
        fleet: FleetRepository,
        trips: TripRepository,
        shipments: ShipmentRepository,
        bookings: BookingRepository,
        matching: MatchingService,
        holds: HoldService,
        clock: Callable[[], datetime],
        events: EventRepository,
        otp_factory: Callable[[], str] | None = None,
        notifications: NotificationRepository | None = None,
    ) -> None:
        self._users = users
        self._fleet = fleet
        self._trips = trips
        self._shipments = shipments
        self._bookings = bookings
        self._matching = matching
        self._holds = holds
        self._clock = clock
        self._events = events
        self._otp_factory = otp_factory or _four_digit_otp
        self._notifications = notifications

    def hold(
        self,
        shipper_id: int,
        shipment_id: int,
        trip_id: int,
        pickup: PickupRequest = PickupRequest(),
    ) -> Booking:
        self._holds.release_expired()
        shipment = self._owned_posted_shipment(shipper_id, shipment_id)
        match = self._match_for_trip(shipment.id, trip_id)
        option = chosen_option(match, shipment, pickup)
        booking = self._bookings.save(
            Booking(
                id=0,
                trip_id=trip_id,
                shipment_id=shipment.id,
                status="held",
                hold_expires_at=self._clock() + timedelta(minutes=HOLD_MINUTES),
                pickup_otp="",
                delivery_otp="",
                estimated_cost=option.price.total,
                extra_distance_km=match.extra_distance_km,
                earliest_pickup=option.pickup_time,
                pickup_option=option.kind,
            )
        )
        self._shipments.update_status(shipment.id, "held")
        logger.info("Held trip %s for shipment %s", trip_id, shipment.id)
        return booking

    def confirm(self, shipper_id: int, booking_id: int) -> Booking:
        self._holds.release_expired()
        booking = self._bookings.find_by_id(booking_id)
        shipment = self._shipments.find_by_id(booking.shipment_id)
        if shipment.shipper_id != shipper_id:
            raise ForbiddenError("You can confirm only your own booking")
        try:
            trip = self._trips.lock(booking.trip_id)
            booking = self._bookings.find_by_id(booking_id)
            self._ensure_hold_is_open(booking)
            match = self._matching.trip_matches_shipment(
                trip.id,
                shipment.id,
                release_holds=False,
                buffered=booking.pickup_option != EXACT,
            )
            if match is None:
                raise EligibilityError("This trip is no longer a match for the shipment")
            ensure_still_possible(booking, match)
            used = self._bookings.used_capacity_kg(trip.id)
            vehicle = self._fleet.find_vehicle_by_id(trip.vehicle_id)
            if used > vehicle.capacity_kg:
                raise EligibilityError("Trip does not have enough free capacity")
            confirmed = self._bookings.confirm(
                booking.id,
                self._otp_factory(),
                self._otp_factory(),
                commit=False,
                response_due_at=self._clock() + timedelta(minutes=DRIVER_RESPONSE_MINUTES),
            )
            self._shipments.update_status(shipment.id, "booked", commit=False)
            self._events.save(
                TripEvent(
                    id=0,
                    trip_id=trip.id,
                    booking_id=confirmed.id,
                    event_type="confirmed",
                    detail=f"Booking confirmed. {booking_summary(confirmed)}",
                ),
                commit=False,
            )
            self._bookings.commit()
        except Exception:
            self._bookings.rollback()
            raise
        self._notify_confirmation(confirmed, trip)
        logger.info("Confirmed booking %s", confirmed.id)
        return confirmed

    def _notify_confirmation(self, booking: Booking, trip: Trip) -> None:
        if self._notifications is None:
            return
        summary = booking_summary(booking)
        due = moment_label(booking.response_due_at)
        messages = {
            trip.driver_id: f"New delivery request {booking.id}. {summary}. Answer by {due}.",
            trip.provider_id: f"Booking {booking.id} confirmed. {summary}. Waiting for the driver.",
        }
        for user_id, message in messages.items():
            self._notifications.save(Notification(id=0, user_id=user_id, message=message))

    def shared_contacts(self, user_id: int, booking_id: int) -> SharedContacts:
        self._holds.release_expired()
        booking = self._bookings.find_by_id(booking_id)
        if booking.status != "confirmed":
            raise EligibilityError("Contacts are shared only after confirmation")
        shipment = self._shipments.find_by_id(booking.shipment_id)
        trip = self._trips.find_by_id(booking.trip_id)
        allowed = {shipment.shipper_id, trip.driver_id, trip.provider_id}
        if user_id not in allowed:
            raise ForbiddenError("Contacts are shared only with the booking parties")
        ensure_accepted(booking)
        shipper = self._users.find_by_id(shipment.shipper_id)
        driver = self._fleet.find_driver_by_id(trip.driver_id)
        vehicle = self._fleet.find_vehicle_by_id(trip.vehicle_id)
        return SharedContacts(
            shipper_name=shipper.name,
            shipper_phone=shipper.phone,
            driver_name=driver.name,
            driver_phone=driver.phone,
            registration_number=vehicle.registration_number,
            goods=shipment.goods,
            weight_kg=Decimal(shipment.weight_kg),
            pickup_location=shipment.pickup_location,
            drop_location=shipment.drop_location,
            earliest_pickup=booking.earliest_pickup,
            pickup_option=booking.pickup_option,
        )

    def release_expired_holds(self) -> None:
        self._holds.release_expired()

    def bookings_for(self, session: Session) -> list[BookingOverview]:
        self._holds.release_expired()
        return [self._overview(booking) for booking in self._bookings_of(session)]

    def _overview(self, booking: Booking) -> BookingOverview:
        trip = self._trips.find_by_id(booking.trip_id)
        vehicle = self._fleet.find_vehicle_by_id(trip.vehicle_id)
        driver = self._fleet.find_driver_by_id(trip.driver_id)
        return BookingOverview(
            booking=booking,
            shipment=self._shipments.find_by_id(booking.shipment_id),
            registration_number=vehicle.registration_number,
            vehicle_type=vehicle.vehicle_type,
            driver_name=driver.name,
        )

    def ensure_party(self, user_id: int, booking_id: int) -> None:
        booking = self._bookings.find_by_id(booking_id)
        shipment = self._shipments.find_by_id(booking.shipment_id)
        trip = self._trips.find_by_id(booking.trip_id)
        if user_id not in {shipment.shipper_id, trip.driver_id, trip.provider_id}:
            raise ForbiddenError("You can use only your own bookings")

    def _bookings_of(self, session: Session) -> list[Booking]:
        if session.role == SHIPPER:
            return self._bookings.list_for_shipper(session.user_id)
        if session.role == PROVIDER:
            return self._bookings.list_for_provider(session.user_id)
        if session.role == DRIVER:
            return self._bookings.list_for_driver(session.user_id)
        raise ForbiddenError("This role has no bookings")

    def _owned_posted_shipment(self, shipper_id: int, shipment_id: int):
        shipment = self._shipments.find_by_id(shipment_id)
        if shipment.shipper_id != shipper_id:
            raise ForbiddenError("You can book only your own shipment")
        if shipment.status != "posted":
            raise EligibilityError("Shipment already has an active booking")
        return shipment

    def _match_for_trip(self, shipment_id: int, trip_id: int) -> Match:
        for match in self._matching.matches_for_shipment(shipment_id):
            if match.trip_id == trip_id:
                return match
        raise EligibilityError("This trip is not a match for the shipment")

    def _ensure_hold_is_open(self, booking: Booking) -> None:
        if booking.status != "held":
            raise EligibilityError("Booking is not on hold")
        if booking.hold_expires_at <= self._clock():
            raise EligibilityError("Hold has expired")


def _four_digit_otp() -> str:
    return f"{secrets.randbelow(10000):04d}"
