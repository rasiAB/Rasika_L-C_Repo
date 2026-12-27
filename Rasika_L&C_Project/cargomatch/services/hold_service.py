import logging
from collections.abc import Callable
from datetime import datetime

from cargomatch.repositories.booking_repository import BookingRepository
from cargomatch.repositories.shipment_repository import ShipmentRepository

logger = logging.getLogger(__name__)


class HoldService:
    def __init__(
        self,
        bookings: BookingRepository,
        shipments: ShipmentRepository,
        clock: Callable[[], datetime],
    ) -> None:
        self._bookings = bookings
        self._shipments = shipments
        self._clock = clock

    def release_expired(self) -> None:
        for booking in self._bookings.list_expired_holds(self._clock()):
            self._bookings.update_status(booking.id, "cancelled")
            self._shipments.update_status(booking.shipment_id, "posted")
            logger.info("Released expired hold %s", booking.id)
