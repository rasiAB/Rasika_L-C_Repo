import logging

import psycopg

from cargomatch.errors import DatabaseError, DuplicateError, NotFoundError
from cargomatch.models.user import ADMIN, PROVIDER, SHIPPER, User

logger = logging.getLogger(__name__)


class UserRepository:
    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def find_by_phone(self, phone: str) -> User:
        row = self._require_one(
            "SELECT * FROM users WHERE phone = %s",
            (phone,),
            "User",
            phone,
        )
        return _user_from_row(row)

    def find_by_id(self, user_id: int) -> User:
        row = self._require_one(
            "SELECT * FROM users WHERE id = %s",
            (user_id,),
            "User",
            str(user_id),
        )
        return _user_from_row(row)

    def phone_exists(self, phone: str) -> bool:
        return self._exists("SELECT id FROM users WHERE phone = %s", (phone,))

    def has_admin(self) -> bool:
        return self._exists("SELECT id FROM users WHERE role = %s", (ADMIN,))

    def business_name(self, user_id: int, role: str) -> str:
        if role == SHIPPER:
            sql = "SELECT business_name FROM shippers WHERE user_id = %s"
        elif role == PROVIDER:
            sql = "SELECT business_name FROM providers WHERE user_id = %s"
        else:
            return ""
        row = self._require_one(sql, (user_id,), "Business", str(user_id))
        return row["business_name"]

    def save_admin(self, user: User) -> User:
        saved = self._insert_user(user)
        self._connection.commit()
        return saved

    def save_shipper(self, user: User, business_name: str) -> User:
        saved = self._insert_user(user)
        self._execute(
            "INSERT INTO shippers (user_id, business_name) VALUES (%s, %s)",
            (saved.id, business_name),
        )
        return saved

    def save_provider(self, user: User, business_name: str) -> User:
        saved = self._insert_user(user)
        self._execute(
            "INSERT INTO providers (user_id, business_name) VALUES (%s, %s)",
            (saved.id, business_name),
        )
        return saved

    def save_driver(self, user: User, provider_id: int | None = None) -> User:
        saved = self._insert_user(user)
        self._execute(
            "INSERT INTO drivers (user_id, provider_id) VALUES (%s, %s)",
            (saved.id, provider_id),
        )
        return saved

    def _insert_user(self, user: User) -> User:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO users (name, phone, password_hash, password_salt, role)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        user.name,
                        user.phone,
                        user.password_hash,
                        user.password_salt,
                        user.role,
                    ),
                )
                row = cursor.fetchone()
        except psycopg.errors.UniqueViolation as error:
            self._connection.rollback()
            raise DuplicateError("Phone", user.phone) from error
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not save user") from error
        logger.info("Saved %s user %s", user.role, user.phone)
        return _user_from_row(row)

    def _require_one(
        self,
        sql: str,
        params: tuple,
        item: str,
        name: str,
    ) -> dict:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                row = cursor.fetchone()
        except psycopg.Error as error:
            raise DatabaseError("Could not read users") from error
        if row is None:
            raise NotFoundError(item, name)
        return row

    def _exists(self, sql: str, params: tuple) -> bool:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                return cursor.fetchone() is not None
        except psycopg.Error as error:
            raise DatabaseError("Could not read users") from error

    def _execute(self, sql: str, params: tuple) -> None:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
            self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not save account details") from error


def _user_from_row(row: dict) -> User:
    return User(
        id=row["id"],
        name=row["name"],
        phone=row["phone"],
        password_hash=row["password_hash"],
        password_salt=row["password_salt"],
        role=row["role"],
    )
