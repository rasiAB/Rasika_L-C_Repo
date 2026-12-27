import logging
from decimal import Decimal

import psycopg

from cargomatch.errors import DatabaseError, NotFoundError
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
                        pickup_window_start, pickup_window_end, status
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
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
                        shipment.status,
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

    def find_by_id(self, shipment_id: int) -> Shipment:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute("SELECT * FROM shipments WHERE id = %s", (shipment_id,))
                row = cursor.fetchone()
        except psycopg.Error as error:
            raise DatabaseError("Could not read shipments") from error
        if row is None:
            raise NotFoundError("Shipment", str(shipment_id))
        return _shipment_from_row(row)

    def list_posted(self) -> list[Shipment]:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    "SELECT * FROM shipments WHERE status = 'posted' ORDER BY id"
                )
                rows = cursor.fetchall()
        except psycopg.Error as error:
            raise DatabaseError("Could not read shipments") from error
        return [_shipment_from_row(row) for row in rows]

    def update_status(
        self,
        shipment_id: int,
        status: str,
        commit: bool = True,
    ) -> Shipment:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE shipments SET status = %s WHERE id = %s RETURNING *",
                    (status, shipment_id),
                )
                row = cursor.fetchone()
            if commit:
                self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not update shipment") from error
        if row is None:
            raise NotFoundError("Shipment", str(shipment_id))
        return _shipment_from_row(row)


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
        status=row["status"],
    )
