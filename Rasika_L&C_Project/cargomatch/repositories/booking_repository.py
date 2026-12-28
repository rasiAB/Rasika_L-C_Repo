import logging
from datetime import datetime
from decimal import Decimal

import psycopg

from cargomatch.errors import DatabaseError, NotFoundError
from cargomatch.models.booking import Booking

logger = logging.getLogger(__name__)

ACTIVE = ("held", "confirmed")


class BookingRepository:
    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def save(self, booking: Booking, commit: bool = True) -> Booking:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO bookings (
                        trip_id, shipment_id, status, hold_expires_at,
                        pickup_otp, delivery_otp, estimated_cost,
                        extra_distance_km, earliest_pickup, pickup_option
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        booking.trip_id,
                        booking.shipment_id,
                        booking.status,
                        booking.hold_expires_at,
                        booking.pickup_otp,
                        booking.delivery_otp,
                        booking.estimated_cost,
                        booking.extra_distance_km,
                        booking.earliest_pickup,
                        booking.pickup_option,
                    ),
                )
                row = cursor.fetchone()
            if commit:
                self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not save booking") from error
        logger.info("Saved booking for shipment %s", booking.shipment_id)
        return _booking_from_row(row)

    def find_by_id(self, booking_id: int) -> Booking:
        row = self._require_one(
            "SELECT * FROM bookings WHERE id = %s",
            (booking_id,),
            booking_id,
        )
        return _booking_from_row(row)

    def find_active_for_shipment(self, shipment_id: int) -> Booking:
        row = self._require_one(
            """
            SELECT * FROM bookings
            WHERE shipment_id = %s AND status IN ('held', 'confirmed')
            """,
            (shipment_id,),
            shipment_id,
        )
        return _booking_from_row(row)

    def list_active_for_trip(self, trip_id: int) -> list[Booking]:
        return self._list(
            """
            SELECT * FROM bookings
            WHERE trip_id = %s AND status IN ('held', 'confirmed')
            ORDER BY id
            """,
            (trip_id,),
        )

    def list_completed_for_provider(self, provider_id: int) -> list[Booking]:
        return self._list(
            """
            SELECT bookings.*
            FROM bookings
            JOIN trips ON trips.id = bookings.trip_id
            WHERE trips.provider_id = %s AND bookings.status = 'completed'
            ORDER BY bookings.id
            """,
            (provider_id,),
        )

    def list_for_shipper(self, shipper_id: int) -> list[Booking]:
        return self._list(
            """
            SELECT bookings.*
            FROM bookings
            JOIN shipments ON shipments.id = bookings.shipment_id
            WHERE shipments.shipper_id = %s
            ORDER BY bookings.id
            """,
            (shipper_id,),
        )

    def list_for_driver(self, driver_id: int) -> list[Booking]:
        return self._list(
            """
            SELECT bookings.*
            FROM bookings
            JOIN trips ON trips.id = bookings.trip_id
            WHERE trips.driver_id = %s
            ORDER BY bookings.id
            """,
            (driver_id,),
        )

    def list_for_provider(self, provider_id: int) -> list[Booking]:
        return self._list(
            """
            SELECT bookings.*
            FROM bookings
            JOIN trips ON trips.id = bookings.trip_id
            WHERE trips.provider_id = %s
            ORDER BY bookings.id
            """,
            (provider_id,),
        )

    def list_expired_holds(self, now: datetime) -> list[Booking]:
        return self._list(
            """
            SELECT * FROM bookings
            WHERE status = 'held' AND hold_expires_at <= %s
            ORDER BY id
            """,
            (now,),
        )

    def used_capacity_kg(self, trip_id: int) -> Decimal:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT COALESCE(SUM(shipments.weight_kg), 0) AS used
                    FROM bookings
                    JOIN shipments ON shipments.id = bookings.shipment_id
                    WHERE bookings.trip_id = %s
                      AND bookings.status IN ('held', 'confirmed')
                    """,
                    (trip_id,),
                )
                row = cursor.fetchone()
        except psycopg.Error as error:
            raise DatabaseError("Could not read booked capacity") from error
        return Decimal(row["used"])

    def update_status(
        self,
        booking_id: int,
        status: str,
        commit: bool = True,
    ) -> Booking:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE bookings SET status = %s WHERE id = %s RETURNING *",
                    (status, booking_id),
                )
                row = cursor.fetchone()
            if commit:
                self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not update booking") from error
        if row is None:
            raise NotFoundError("Booking", str(booking_id))
        return _booking_from_row(row)

    def confirm(
        self,
        booking_id: int,
        pickup_otp: str,
        delivery_otp: str,
        commit: bool = True,
        response_due_at: datetime | None = None,
    ) -> Booking:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE bookings
                    SET status = 'confirmed',
                        pickup_otp = %s,
                        delivery_otp = %s,
                        driver_response = 'pending',
                        response_due_at = %s
                    WHERE id = %s
                    RETURNING *
                    """,
                    (pickup_otp, delivery_otp, response_due_at, booking_id),
                )
                row = cursor.fetchone()
            if commit:
                self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not confirm booking") from error
        if row is None:
            raise NotFoundError("Booking", str(booking_id))
        return _booking_from_row(row)

    def respond(
        self,
        booking_id: int,
        response: str,
        status: str,
        commit: bool = True,
    ) -> Booking:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE bookings
                    SET driver_response = %s, status = %s
                    WHERE id = %s
                    RETURNING *
                    """,
                    (response, status, booking_id),
                )
                row = cursor.fetchone()
            if commit:
                self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not update booking") from error
        if row is None:
            raise NotFoundError("Booking", str(booking_id))
        return _booking_from_row(row)

    def list_overdue_responses(self, now: datetime) -> list[Booking]:
        return self._list(
            """
            SELECT * FROM bookings
            WHERE status = 'confirmed'
              AND driver_response = 'pending'
              AND response_due_at <= %s
            ORDER BY id
            """,
            (now,),
        )

    def update_earliest_pickup(
        self,
        booking_id: int,
        earliest_pickup: datetime,
    ) -> Booking:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE bookings
                    SET earliest_pickup = %s
                    WHERE id = %s
                    RETURNING *
                    """,
                    (earliest_pickup, booking_id),
                )
                row = cursor.fetchone()
            self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not update booking") from error
        if row is None:
            raise NotFoundError("Booking", str(booking_id))
        return _booking_from_row(row)

    def commit(self) -> None:
        self._connection.commit()

    def rollback(self) -> None:
        self._connection.rollback()

    def _require_one(self, sql: str, params: tuple, booking_id: int) -> dict:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                row = cursor.fetchone()
        except psycopg.Error as error:
            raise DatabaseError("Could not read bookings") from error
        if row is None:
            raise NotFoundError("Booking", str(booking_id))
        return row

    def _list(self, sql: str, params: tuple) -> list[Booking]:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                rows = cursor.fetchall()
        except psycopg.Error as error:
            raise DatabaseError("Could not read bookings") from error
        return [_booking_from_row(row) for row in rows]


def _booking_from_row(row: dict) -> Booking:
    return Booking(
        id=row["id"],
        trip_id=row["trip_id"],
        shipment_id=row["shipment_id"],
        status=row["status"],
        hold_expires_at=row["hold_expires_at"],
        pickup_otp=row["pickup_otp"] or "",
        delivery_otp=row["delivery_otp"] or "",
        estimated_cost=Decimal(row["estimated_cost"]),
        extra_distance_km=Decimal(row["extra_distance_km"]),
        earliest_pickup=row["earliest_pickup"],
        pickup_option=row["pickup_option"],
        driver_response=row["driver_response"],
        response_due_at=row["response_due_at"],
    )
