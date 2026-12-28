import logging

import psycopg

from cargomatch.errors import DatabaseError, NotFoundError
from cargomatch.models.trip import Trip

logger = logging.getLogger(__name__)


class TripRepository:
    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def save(self, trip: Trip) -> Trip:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO trips (
                        provider_id, vehicle_id, driver_id, origin,
                        drop_point, arrival_time, unload_minutes, status, delay_minutes
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        trip.provider_id,
                        trip.vehicle_id,
                        trip.driver_id,
                        trip.origin,
                        trip.drop_point,
                        trip.arrival_time,
                        trip.unload_minutes,
                        trip.status,
                        trip.delay_minutes,
                    ),
                )
                row = cursor.fetchone()
            self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not save trip") from error
        logger.info("Saved trip for provider %s", trip.provider_id)
        return _trip_from_row(row)

    def list_for_provider(self, provider_id: int) -> list[Trip]:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT * FROM trips
                    WHERE provider_id = %s
                    ORDER BY id
                    """,
                    (provider_id,),
                )
                rows = cursor.fetchall()
        except psycopg.Error as error:
            raise DatabaseError("Could not read trips") from error
        return [_trip_from_row(row) for row in rows]

    def list_for_driver(self, driver_id: int) -> list[Trip]:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    "SELECT * FROM trips WHERE driver_id = %s ORDER BY id",
                    (driver_id,),
                )
                rows = cursor.fetchall()
        except psycopg.Error as error:
            raise DatabaseError("Could not read trips") from error
        return [_trip_from_row(row) for row in rows]

    def find_by_id(self, trip_id: int) -> Trip:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute("SELECT * FROM trips WHERE id = %s", (trip_id,))
                row = cursor.fetchone()
        except psycopg.Error as error:
            raise DatabaseError("Could not read trips") from error
        if row is None:
            raise NotFoundError("Trip", str(trip_id))
        return _trip_from_row(row)

    def list_open(self) -> list[Trip]:
        return self._list_by_status(("posted", "in_progress"))

    def has_unfinished_vehicle(self, vehicle_id: int) -> bool:
        return self._exists(
            """
            SELECT id FROM trips
            WHERE vehicle_id = %s AND status <> 'completed'
            """,
            (vehicle_id,),
        )

    def has_unfinished_driver(self, driver_id: int) -> bool:
        return self._exists(
            """
            SELECT id FROM trips
            WHERE driver_id = %s AND status <> 'completed'
            """,
            (driver_id,),
        )

    def lock(self, trip_id: int) -> Trip:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    "SELECT * FROM trips WHERE id = %s FOR UPDATE",
                    (trip_id,),
                )
                row = cursor.fetchone()
        except psycopg.Error as error:
            raise DatabaseError("Could not lock trip") from error
        if row is None:
            raise NotFoundError("Trip", str(trip_id))
        return _trip_from_row(row)

    def update_status(self, trip_id: int, status: str) -> Trip:
        return self._update(
            "UPDATE trips SET status = %s WHERE id = %s RETURNING *",
            (status, trip_id),
            trip_id,
        )

    def add_delay(self, trip_id: int, delay_minutes: int) -> Trip:
        return self._update(
            """
            UPDATE trips
            SET delay_minutes = delay_minutes + %s
            WHERE id = %s
            RETURNING *
            """,
            (delay_minutes, trip_id),
            trip_id,
        )

    def _list_by_status(self, statuses: tuple[str, ...]) -> list[Trip]:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    "SELECT * FROM trips WHERE status = ANY(%s) ORDER BY id",
                    (list(statuses),),
                )
                rows = cursor.fetchall()
        except psycopg.Error as error:
            raise DatabaseError("Could not read trips") from error
        return [_trip_from_row(row) for row in rows]

    def _exists(self, sql: str, params: tuple) -> bool:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                return cursor.fetchone() is not None
        except psycopg.Error as error:
            raise DatabaseError("Could not read trips") from error

    def _update(self, sql: str, params: tuple, trip_id: int) -> Trip:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                row = cursor.fetchone()
            self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not update trip") from error
        if row is None:
            raise NotFoundError("Trip", str(trip_id))
        return _trip_from_row(row)


def _trip_from_row(row: dict) -> Trip:
    return Trip(
        id=row["id"],
        provider_id=row["provider_id"],
        vehicle_id=row["vehicle_id"],
        driver_id=row["driver_id"],
        origin=row["origin"],
        drop_point=row["drop_point"],
        arrival_time=row["arrival_time"],
        unload_minutes=row["unload_minutes"],
        status=row["status"],
        delay_minutes=row["delay_minutes"],
    )
