import logging
from decimal import Decimal

import psycopg

from cargomatch.errors import DatabaseError
from cargomatch.models.shipment import Shipment

logger = logging.getLogger(__name__)


class ShipmentRepository:
    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def save(self, shipment: Shipment) -> Shipment:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO shipments (
                        shipper_id, goods, weight_kg, handling_type,
                        pickup_location, drop_location,
                        pickup_window_start, pickup_window_end
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        shipment.shipper_id,
                        shipment.goods,
                        shipment.weight_kg,
                        shipment.handling_type,
                        shipment.pickup_location,
                        shipment.drop_location,
                        shipment.pickup_window_start,
                        shipment.pickup_window_end,
                    ),
                )
                row = cursor.fetchone()
            self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not save shipment") from error
        logger.info("Saved shipment for shipper %s", shipment.shipper_id)
        return _shipment_from_row(row)

    def list_for_shipper(self, shipper_id: int) -> list[Shipment]:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT * FROM shipments
                    WHERE shipper_id = %s
                    ORDER BY id
                    """,
                    (shipper_id,),
                )
                rows = cursor.fetchall()
        except psycopg.Error as error:
            raise DatabaseError("Could not read shipments") from error
        return [_shipment_from_row(row) for row in rows]


def _shipment_from_row(row: dict) -> Shipment:
    return Shipment(
        id=row["id"],
        shipper_id=row["shipper_id"],
        goods=row["goods"],
        weight_kg=Decimal(row["weight_kg"]),
        handling_type=row["handling_type"],
        pickup_location=row["pickup_location"],
        drop_location=row["drop_location"],
        pickup_window_start=row["pickup_window_start"],
        pickup_window_end=row["pickup_window_end"],
    )
