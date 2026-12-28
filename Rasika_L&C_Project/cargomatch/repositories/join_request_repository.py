import logging

import psycopg

from cargomatch.errors import DatabaseError, DuplicateError, NotFoundError
from cargomatch.models.join_request import JoinRequest

logger = logging.getLogger(__name__)


class JoinRequestRepository:
    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def save(self, request: JoinRequest) -> JoinRequest:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO driver_join_requests (provider_id, driver_id, status)
                    VALUES (%s, %s, %s)
                    RETURNING *
                    """,
                    (request.provider_id, request.driver_id, request.status),
                )
                row = cursor.fetchone()
            self._connection.commit()
        except psycopg.errors.UniqueViolation as error:
            self._connection.rollback()
            raise DuplicateError("Join request", str(request.driver_id)) from error
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not save join request") from error
        logger.info("Saved join request for driver %s", request.driver_id)
        return _request_from_row(row)

    def find_by_id(self, request_id: int) -> JoinRequest:
        rows = self._list("SELECT * FROM driver_join_requests WHERE id = %s", (request_id,))
        if not rows:
            raise NotFoundError("Join request", str(request_id))
        return rows[0]

    def list_pending_for_driver(self, driver_id: int) -> list[JoinRequest]:
        return self._list(
            """
            SELECT * FROM driver_join_requests
            WHERE driver_id = %s AND status = 'pending'
            ORDER BY id
            """,
            (driver_id,),
        )

    def list_pending_for_provider(self, provider_id: int) -> list[JoinRequest]:
        return self._list(
            """
            SELECT * FROM driver_join_requests
            WHERE provider_id = %s AND status = 'pending'
            ORDER BY id
            """,
            (provider_id,),
        )

    def decline(self, request_id: int) -> JoinRequest:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE driver_join_requests SET status = 'declined'
                    WHERE id = %s RETURNING *
                    """,
                    (request_id,),
                )
                row = cursor.fetchone()
            self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not update join request") from error
        if row is None:
            raise NotFoundError("Join request", str(request_id))
        return _request_from_row(row)

    def accept(self, request: JoinRequest) -> bool:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE drivers SET provider_id = %s
                    WHERE user_id = %s AND provider_id IS NULL
                    """,
                    (request.provider_id, request.driver_id),
                )
                if cursor.rowcount == 0:
                    self._connection.rollback()
                    return False
                cursor.execute(
                    """
                    UPDATE driver_join_requests
                    SET status = CASE WHEN id = %s THEN 'accepted' ELSE 'declined' END
                    WHERE driver_id = %s AND status = 'pending'
                    """,
                    (request.id, request.driver_id),
                )
            self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not accept join request") from error
        return True

    def _list(self, sql: str, params: tuple) -> list[JoinRequest]:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                rows = cursor.fetchall()
        except psycopg.Error as error:
            raise DatabaseError("Could not read join requests") from error
        return [_request_from_row(row) for row in rows]


def _request_from_row(row: dict) -> JoinRequest:
    return JoinRequest(
        id=row["id"],
        provider_id=row["provider_id"],
        driver_id=row["driver_id"],
        status=row["status"],
    )
