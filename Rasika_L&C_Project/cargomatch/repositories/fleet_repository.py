import logging
from decimal import Decimal

import psycopg

from cargomatch.errors import DatabaseError, DuplicateError, NotFoundError
from cargomatch.models.fleet import Driver, Vehicle

logger = logging.getLogger(__name__)


class FleetRepository:
    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def save_vehicle(self, vehicle: Vehicle) -> Vehicle:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO vehicles (
                        provider_id, registration_number, vehicle_type, capacity_kg
                    )
                    VALUES (%s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        vehicle.provider_id,
                        vehicle.registration_number,
                        vehicle.vehicle_type,
                        vehicle.capacity_kg,
                    ),
                )
                row = cursor.fetchone()
            self._connection.commit()
        except psycopg.errors.UniqueViolation as error:
            self._connection.rollback()
            raise DuplicateError("Registration number", vehicle.registration_number) from error
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not save vehicle") from error
        logger.info("Saved vehicle %s", vehicle.registration_number)
        return _vehicle_from_row(row)

    def find_vehicle_by_registration(self, registration_number: str) -> Vehicle:
        row = self._require_one(
            "SELECT * FROM vehicles WHERE registration_number = %s",
            (registration_number,),
            "Vehicle",
            registration_number,
        )
        return _vehicle_from_row(row)

    def find_vehicle_by_id(self, vehicle_id: int) -> Vehicle:
        row = self._require_one(
            "SELECT * FROM vehicles WHERE id = %s",
            (vehicle_id,),
            "Vehicle",
            str(vehicle_id),
        )
        return _vehicle_from_row(row)

    def list_vehicles(self, provider_id: int) -> list[Vehicle]:
        rows = self._fetch_all(
            "SELECT * FROM vehicles WHERE provider_id = %s ORDER BY id",
            (provider_id,),
        )
        return [_vehicle_from_row(row) for row in rows]

    def registration_exists(self, registration_number: str) -> bool:
        return self._exists(
            "SELECT id FROM vehicles WHERE registration_number = %s",
            (registration_number,),
        )

    def find_driver_by_phone(self, phone: str) -> Driver:
        row = self._require_one(
            """
            SELECT drivers.user_id, drivers.provider_id, users.name, users.phone
            FROM drivers
            JOIN users ON users.id = drivers.user_id
            WHERE users.phone = %s
            """,
            (phone,),
            "Driver",
            phone,
        )
        return _driver_from_row(row)

    def find_driver_by_id(self, driver_id: int) -> Driver:
        row = self._require_one(
            """
            SELECT drivers.user_id, drivers.provider_id, users.name, users.phone
            FROM drivers
            JOIN users ON users.id = drivers.user_id
            WHERE drivers.user_id = %s
            """,
            (driver_id,),
            "Driver",
            str(driver_id),
        )
        return _driver_from_row(row)

    def list_drivers(self, provider_id: int) -> list[Driver]:
        rows = self._fetch_all(
            """
            SELECT drivers.user_id, drivers.provider_id, users.name, users.phone
            FROM drivers
            JOIN users ON users.id = drivers.user_id
            WHERE drivers.provider_id = %s
            ORDER BY drivers.user_id
            """,
            (provider_id,),
        )
        return [_driver_from_row(row) for row in rows]

    def _require_one(self, sql: str, params: tuple, item: str, name: str) -> dict:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                row = cursor.fetchone()
        except psycopg.Error as error:
            raise DatabaseError("Could not read fleet records") from error
        if row is None:
            raise NotFoundError(item, name)
        return row

    def _fetch_all(self, sql: str, params: tuple) -> list[dict]:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                return list(cursor.fetchall())
        except psycopg.Error as error:
            raise DatabaseError("Could not read fleet records") from error

    def _exists(self, sql: str, params: tuple) -> bool:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                return cursor.fetchone() is not None
        except psycopg.Error as error:
            raise DatabaseError("Could not read fleet records") from error


def _vehicle_from_row(row: dict) -> Vehicle:
    return Vehicle(
        id=row["id"],
        provider_id=row["provider_id"],
        registration_number=row["registration_number"],
        vehicle_type=row["vehicle_type"],
        capacity_kg=Decimal(row["capacity_kg"]),
    )


def _driver_from_row(row: dict) -> Driver:
    return Driver(
        user_id=row["user_id"],
        provider_id=row["provider_id"],
        name=row["name"],
        phone=row["phone"],
    )
