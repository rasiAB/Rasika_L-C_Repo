import logging

import psycopg

from cargomatch.errors import DatabaseError, DuplicateError, NotFoundError
from cargomatch.models.fleet import (
    DriverLicence,
    PendingLicence,
    PendingVehicleDocument,
    VehicleDocument,
)

logger = logging.getLogger(__name__)


class DocumentRepository:
    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def find_vehicle_document(self, vehicle_id: int, document_type: str) -> VehicleDocument:
        row = self._require_one(
            """
            SELECT * FROM vehicle_documents
            WHERE vehicle_id = %s AND document_type = %s
            """,
            (vehicle_id, document_type),
            "Vehicle document",
            f"{vehicle_id}:{document_type}",
        )
        return _vehicle_document_from_row(row)

    def find_vehicle_document_by_id(self, document_id: int) -> VehicleDocument:
        row = self._require_one(
            "SELECT * FROM vehicle_documents WHERE id = %s",
            (document_id,),
            "Vehicle document",
            str(document_id),
        )
        return _vehicle_document_from_row(row)

    def list_vehicle_documents(self, vehicle_id: int) -> list[VehicleDocument]:
        rows = self._fetch_all(
            """
            SELECT * FROM vehicle_documents
            WHERE vehicle_id = %s
            ORDER BY document_type
            """,
            (vehicle_id,),
        )
        return [_vehicle_document_from_row(row) for row in rows]

    def list_pending_vehicle_documents(self) -> list[PendingVehicleDocument]:
        rows = self._fetch_all(
            """
            SELECT vehicle_documents.id,
                   vehicles.registration_number,
                   vehicle_documents.document_type,
                   vehicle_documents.document_number,
                   vehicle_documents.expiry_date
            FROM vehicle_documents
            JOIN vehicles ON vehicles.id = vehicle_documents.vehicle_id
            WHERE vehicle_documents.status = 'pending'
            ORDER BY vehicle_documents.id
            """,
            (),
        )
        return [_pending_vehicle_document_from_row(row) for row in rows]

    def save_vehicle_document(self, document: VehicleDocument) -> VehicleDocument:
        if document.id == 0:
            return self._insert_vehicle_document(document)
        return self._update_vehicle_document(document)

    def find_licence_by_driver(self, driver_id: int) -> DriverLicence:
        row = self._require_one(
            "SELECT * FROM driver_documents WHERE driver_id = %s",
            (driver_id,),
            "Driver licence",
            str(driver_id),
        )
        return _licence_from_row(row)

    def find_licence_by_id(self, licence_id: int) -> DriverLicence:
        row = self._require_one(
            "SELECT * FROM driver_documents WHERE id = %s",
            (licence_id,),
            "Driver licence",
            str(licence_id),
        )
        return _licence_from_row(row)

    def list_pending_licences(self) -> list[PendingLicence]:
        rows = self._fetch_all(
            """
            SELECT driver_documents.id,
                   users.phone,
                   driver_documents.licence_number,
                   driver_documents.licence_type,
                   driver_documents.expiry_date
            FROM driver_documents
            JOIN users ON users.id = driver_documents.driver_id
            WHERE driver_documents.status = 'pending'
            ORDER BY driver_documents.id
            """,
            (),
        )
        return [_pending_licence_from_row(row) for row in rows]

    def licence_number_exists(self, licence_number: str) -> bool:
        return self._exists(
            "SELECT id FROM driver_documents WHERE licence_number = %s",
            (licence_number,),
        )

    def save_licence(self, licence: DriverLicence) -> DriverLicence:
        if licence.id == 0:
            return self._insert_licence(licence)
        return self._update_licence(licence)

    def update_vehicle_document_status(self, document_id: int, status: str) -> VehicleDocument:
        self._execute(
            "UPDATE vehicle_documents SET status = %s WHERE id = %s",
            (status, document_id),
        )
        return self.find_vehicle_document_by_id(document_id)

    def list_vehicle_documents_all(self) -> list[VehicleDocument]:
        rows = self._fetch_all(
            "SELECT * FROM vehicle_documents ORDER BY id",
            (),
        )
        return [_vehicle_document_from_row(row) for row in rows]

    def list_licences(self) -> list[DriverLicence]:
        rows = self._fetch_all(
            "SELECT * FROM driver_documents ORDER BY id",
            (),
        )
        return [_licence_from_row(row) for row in rows]

    def update_licence_status(self, licence_id: int, status: str) -> DriverLicence:
        self._execute(
            "UPDATE driver_documents SET status = %s WHERE id = %s",
            (status, licence_id),
        )
        return self.find_licence_by_id(licence_id)

    def _insert_vehicle_document(self, document: VehicleDocument) -> VehicleDocument:
        row = self._write(
            """
            INSERT INTO vehicle_documents (
                vehicle_id, document_type, document_number, expiry_date, status
            )
            VALUES (%s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                document.vehicle_id,
                document.document_type,
                document.document_number,
                document.expiry_date,
                document.status,
            ),
            "Could not save vehicle document",
        )
        logger.info("Saved %s document for vehicle %s", document.document_type, document.vehicle_id)
        return _vehicle_document_from_row(row)

    def _update_vehicle_document(self, document: VehicleDocument) -> VehicleDocument:
        row = self._write(
            """
            UPDATE vehicle_documents
            SET document_number = %s, expiry_date = %s, status = %s
            WHERE id = %s
            RETURNING *
            """,
            (
                document.document_number,
                document.expiry_date,
                document.status,
                document.id,
            ),
            "Could not update vehicle document",
        )
        logger.info("Updated %s document for vehicle %s", document.document_type, document.vehicle_id)
        return _vehicle_document_from_row(row)

    def _insert_licence(self, licence: DriverLicence) -> DriverLicence:
        try:
            row = self._write(
                """
                INSERT INTO driver_documents (
                    driver_id, licence_number, licence_type, expiry_date, status
                )
                VALUES (%s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    licence.driver_id,
                    licence.licence_number,
                    licence.licence_type,
                    licence.expiry_date,
                    licence.status,
                ),
                "Could not save driver licence",
            )
        except DuplicateError:
            raise
        logger.info("Saved licence for driver %s", licence.driver_id)
        return _licence_from_row(row)

    def _update_licence(self, licence: DriverLicence) -> DriverLicence:
        try:
            row = self._write(
                """
                UPDATE driver_documents
                SET licence_number = %s, licence_type = %s, expiry_date = %s, status = %s
                WHERE id = %s
                RETURNING *
                """,
                (
                    licence.licence_number,
                    licence.licence_type,
                    licence.expiry_date,
                    licence.status,
                    licence.id,
                ),
                "Could not update driver licence",
            )
        except DuplicateError:
            raise
        logger.info("Updated licence for driver %s", licence.driver_id)
        return _licence_from_row(row)

    def _write(self, sql: str, params: tuple, message: str) -> dict:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                row = cursor.fetchone()
            self._connection.commit()
        except psycopg.errors.UniqueViolation as error:
            self._connection.rollback()
            raise DuplicateError("Document", "unique constraint") from error
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError(message) from error
        return row

    def _execute(self, sql: str, params: tuple) -> None:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
            self._connection.commit()
        except psycopg.Error as error:
            self._connection.rollback()
            raise DatabaseError("Could not update document status") from error

    def _require_one(self, sql: str, params: tuple, item: str, name: str) -> dict:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                row = cursor.fetchone()
        except psycopg.Error as error:
            raise DatabaseError("Could not read documents") from error
        if row is None:
            raise NotFoundError(item, name)
        return row

    def _fetch_all(self, sql: str, params: tuple) -> list[dict]:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                return list(cursor.fetchall())
        except psycopg.Error as error:
            raise DatabaseError("Could not read documents") from error

    def _exists(self, sql: str, params: tuple) -> bool:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql, params)
                return cursor.fetchone() is not None
        except psycopg.Error as error:
            raise DatabaseError("Could not read documents") from error


def _vehicle_document_from_row(row: dict) -> VehicleDocument:
    return VehicleDocument(
        id=row["id"],
        vehicle_id=row["vehicle_id"],
        document_type=row["document_type"],
        document_number=row["document_number"],
        expiry_date=row["expiry_date"],
        status=row["status"],
    )


def _licence_from_row(row: dict) -> DriverLicence:
    return DriverLicence(
        id=row["id"],
        driver_id=row["driver_id"],
        licence_number=row["licence_number"],
        licence_type=row["licence_type"],
        expiry_date=row["expiry_date"],
        status=row["status"],
    )


def _pending_vehicle_document_from_row(row: dict) -> PendingVehicleDocument:
    return PendingVehicleDocument(
        id=row["id"],
        registration_number=row["registration_number"],
        document_type=row["document_type"],
        document_number=row["document_number"],
        expiry_date=row["expiry_date"],
    )


def _pending_licence_from_row(row: dict) -> PendingLicence:
    return PendingLicence(
        id=row["id"],
        driver_phone=row["phone"],
        licence_number=row["licence_number"],
        licence_type=row["licence_type"],
        expiry_date=row["expiry_date"],
    )
