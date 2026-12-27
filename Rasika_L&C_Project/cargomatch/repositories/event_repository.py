import logging

import psycopg

from cargomatch.errors import DatabaseError
from cargomatch.models.tracking import TripEvent

logger = logging.getLogger(__name__)


class EventRepository:
    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def save(self, event: TripEvent, commit: bool = True) -> TripEvent:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO trip_events (trip_id, booking_id, event_type, detail)
                    VALUES (%s, %s, %s, %s)
                    RETURNING *
                    """,
                    (event.trip_id, event.booking_id, event.event_type, event.detail),
                )
                row = cursor.fetchone()
            if commit:
                self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not save tracking event") from error
        logger.info("Saved %s event for trip %s", event.event_type, event.trip_id)
        return _event_from_row(row)

    def list_for_booking(self, booking_id: int) -> list[TripEvent]:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT * FROM trip_events
                    WHERE booking_id = %s
                    ORDER BY id
                    """,
                    (booking_id,),
                )
                rows = cursor.fetchall()
        except psycopg.Error as error:
            raise DatabaseError("Could not read tracking events") from error
        return [_event_from_row(row) for row in rows]


def _event_from_row(row: dict) -> TripEvent:
    return TripEvent(
        id=row["id"],
        trip_id=row["trip_id"],
        booking_id=row["booking_id"],
        event_type=row["event_type"],
        detail=row["detail"],
        created_at=row["created_at"],
    )
