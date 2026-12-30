import logging

from cargomatch.errors import ForbiddenError, NotFoundError, ValidationError
from cargomatch.models.shipment import HANDLING_TYPES, NewShipment, Shipment
from cargomatch.repositories.shipment_repository import ShipmentRepository
from cargomatch.services.pickup import preferred_time
from cargomatch.services.validation import (
    require_choice,
    require_datetime,
    require_location,
    require_positive_number,
    require_text,
)

logger = logging.getLogger(__name__)


class ShipmentService:
    def __init__(self, shipments: ShipmentRepository) -> None:
        self._shipments = shipments

    def post_shipment(
        self,
        shipper_id: int,
        details: NewShipment,
        preferred_pickup: str = "",
    ) -> Shipment:
        start = require_datetime(details.pickup_window_start, "Pickup window start")
        end = require_datetime(details.pickup_window_end, "Pickup window end")
        if end <= start:
            raise ValidationError("Pickup window end must be after start")
        preferred_time(preferred_pickup, start, end)
        pickup = _known_location(details.pickup_location, "Pickup location")
        drop = _known_location(details.drop_location, "Drop location")
        shipment = Shipment(
            id=0,
            shipper_id=shipper_id,
            goods=require_text(details.goods, "Goods"),
            weight_kg=require_positive_number(details.weight_kg, "Weight"),
            handling_type=require_choice(
                details.handling_type,
                "Handling type",
                HANDLING_TYPES,
            ),
            pickup_location=pickup,
            drop_location=drop,
            pickup_window_start=start,
            pickup_window_end=end,
            status="posted",
        )
        saved = self._shipments.save(shipment)
        logger.info("Shipper %s posted shipment %s", shipper_id, saved.id)
        return saved

    def list_shipments(self, shipper_id: int) -> list[Shipment]:
        return self._shipments.list_for_shipper(shipper_id)

    def owned_shipment(self, shipper_id: int, shipment_id: int) -> Shipment:
        shipment = self._shipments.find_by_id(shipment_id)
        if shipment.shipper_id != shipper_id:
            raise ForbiddenError("You can use only your own shipments")
        return shipment


def _known_location(name: str, field: str) -> str:
    try:
        return require_location(name, field)
    except NotFoundError as error:
        raise ValidationError(f"{field} is not in the configured location list") from error
