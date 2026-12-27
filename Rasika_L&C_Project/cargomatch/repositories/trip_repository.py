import logging

import psycopg

from cargomatch.errors import DatabaseError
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
                        drop_point, arrival_time, unload_minutes
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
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
    )
