import logging
from collections.abc import Callable
from datetime import datetime

from cargomatch.repositories.booking_repository import BookingRepository
from cargomatch.repositories.shipment_repository import ShipmentRepository
from cargomatch.services.delivery_service import DeliveryService

logger = logging.getLogger(__name__)


class HoldService:
    def __init__(
        self,
        bookings: BookingRepository,
        shipments: ShipmentRepository,
        clock: Callable[[], datetime],
        deliveries: DeliveryService | None = None,
    ) -> None:
        self._bookings = bookings
        self._shipments = shipments
        self._clock = clock
        self._deliveries = deliveries

    def release_expired(self) -> None:
        if self._deliveries is not None:
            self._deliveries.expire_overdue()
        for booking in self._bookings.list_expired_holds(self._clock()):
            self._bookings.update_status(booking.id, "cancelled")
            self._shipments.update_status(booking.shipment_id, "posted")
            logger.info("Released expired hold %s", booking.id)
