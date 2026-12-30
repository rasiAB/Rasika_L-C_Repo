import logging

import psycopg

from cargomatch.errors import DatabaseError, DuplicateError, NotFoundError
from cargomatch.models.rating import Rating

logger = logging.getLogger(__name__)


class RatingRepository:
    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def save(self, rating: Rating) -> Rating:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO ratings (booking_id, rater_id, ratee_id, score)
                    VALUES (%s, %s, %s, %s)
                    RETURNING *
                    """,
                    (rating.booking_id, rating.rater_id, rating.ratee_id, rating.score),
                )
                row = cursor.fetchone()
            self._connection.commit()
        except psycopg.errors.UniqueViolation as error:
            self._connection.rollback()
            raise DuplicateError("Rating", str(rating.booking_id)) from error
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not save rating") from error
        logger.info("Saved rating for booking %s", rating.booking_id)
        return _rating_from_row(row)

    def find_by_booking_and_rater(self, booking_id: int, rater_id: int) -> Rating:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT * FROM ratings
                    WHERE booking_id = %s AND rater_id = %s
                    """,
                    (booking_id, rater_id),
                )
                row = cursor.fetchone()
        except psycopg.Error as error:
            raise DatabaseError("Could not read ratings") from error
        if row is None:
            raise NotFoundError("Rating", f"{booking_id}:{rater_id}")
        return _rating_from_row(row)

    def list_for_ratee(self, ratee_id: int) -> list[Rating]:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    "SELECT * FROM ratings WHERE ratee_id = %s ORDER BY id",
                    (ratee_id,),
                )
                rows = cursor.fetchall()
        except psycopg.Error as error:
            raise DatabaseError("Could not read ratings") from error
        return [_rating_from_row(row) for row in rows]


def _rating_from_row(row: dict) -> Rating:
    return Rating(
        id=row["id"],
        booking_id=row["booking_id"],
        rater_id=row["rater_id"],
        ratee_id=row["ratee_id"],
        score=row["score"],
        created_at=row["created_at"],
    )
