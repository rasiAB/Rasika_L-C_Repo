import unittest
from pathlib import Path

from cargomatch.errors import CargoMatchError
from cargomatch.repositories.connection import apply_schema, connect, table_names
from config import PROJECT_DIR, load_database_settings

REQUIRED_TABLES = (
    "users",
    "shippers",
    "providers",
    "drivers",
    "driver_join_requests",
    "driver_documents",
    "vehicles",
    "vehicle_documents",
    "shipments",
    "trips",
    "bookings",
    "trip_events",
    "notifications",
    "ratings",
)


class SchemaFileTest(unittest.TestCase):
    def test_schema_defines_required_tables(self) -> None:
        sql = (PROJECT_DIR / "schema.sql").read_text(encoding="utf-8")

        for table in REQUIRED_TABLES:
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", sql)

    def test_schema_enforces_unique_phone_registration_and_licence(self) -> None:
        sql = (PROJECT_DIR / "schema.sql").read_text(encoding="utf-8")

        self.assertIn("phone TEXT NOT NULL UNIQUE", sql)
        self.assertIn("registration_number TEXT NOT NULL UNIQUE", sql)
        self.assertIn("licence_number TEXT NOT NULL UNIQUE", sql)

    def test_schema_keeps_one_active_booking_per_shipment(self) -> None:
        sql = (PROJECT_DIR / "schema.sql").read_text(encoding="utf-8")

        self.assertIn("bookings_one_active_per_shipment", sql)
        self.assertIn("WHERE status IN ('held', 'confirmed')", sql)


class SchemaConnectionTest(unittest.TestCase):
    def test_apply_schema_creates_required_tables(self) -> None:
        try:
            settings = load_database_settings()
            connection = connect(settings)
        except CargoMatchError as error:
            self.skipTest(str(error))

        try:
            apply_schema(connection)
            names = table_names(connection)
        finally:
            connection.close()

        for table in REQUIRED_TABLES:
            self.assertIn(table, names)


if __name__ == "__main__":
    unittest.main()
