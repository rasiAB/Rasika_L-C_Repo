import logging

import psycopg

from cargomatch.errors import DatabaseError, NotFoundError
from cargomatch.models.notification import Notification

logger = logging.getLogger(__name__)


class NotificationRepository:
    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def save(self, notification: Notification) -> Notification:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO notifications (user_id, message)
                    VALUES (%s, %s)
                    RETURNING *
                    """,
                    (notification.user_id, notification.message),
                )
                row = cursor.fetchone()
            self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not save notification") from error
        logger.info("Saved notification for user %s", notification.user_id)
        return _notification_from_row(row)

    def list_for_user(self, user_id: int) -> list[Notification]:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT * FROM notifications
                    WHERE user_id = %s
                    ORDER BY id
                    """,
                    (user_id,),
                )
                rows = cursor.fetchall()
        except psycopg.Error as error:
            raise DatabaseError("Could not read notifications") from error
        return [_notification_from_row(row) for row in rows]

    def mark_read(self, notification_id: int) -> Notification:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE notifications
                    SET is_read = TRUE
                    WHERE id = %s
                    RETURNING *
                    """,
                    (notification_id,),
                )
                row = cursor.fetchone()
            self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not update notification") from error
        if row is None:
            raise NotFoundError("Notification", str(notification_id))
        return _notification_from_row(row)


def _notification_from_row(row: dict) -> Notification:
    return Notification(
        id=row["id"],
        user_id=row["user_id"],
        message=row["message"],
        is_read=row["is_read"],
        created_at=row["created_at"],
    )
