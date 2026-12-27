import logging
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from cargomatch.errors import DatabaseError
from cargomatch.models import DatabaseSettings
from config import PROJECT_DIR

logger = logging.getLogger(__name__)

SCHEMA_FILE = PROJECT_DIR / "schema.sql"


def connect(settings: DatabaseSettings) -> psycopg.Connection:
    try:
        connection = psycopg.connect(
            host=settings.host,
            port=settings.port,
            dbname=settings.name,
            user=settings.user,
            password=settings.password,
            row_factory=dict_row,
        )
    except psycopg.Error as error:
        raise DatabaseError(f"Could not connect to database {settings.name}") from error
    logger.info("Connected to database %s", settings.name)
    return connection


def apply_schema(connection: psycopg.Connection, schema_file: Path = SCHEMA_FILE) -> None:
    sql = schema_file.read_text(encoding="utf-8")
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql)
        connection.commit()
    except psycopg.Error as error:
        connection.rollback()
        raise DatabaseError("Could not apply database schema") from error
    logger.info("Database schema is ready")


def table_names(connection: psycopg.Connection) -> list[str]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            ORDER BY table_name
            """
        )
        rows = cursor.fetchall()
    return [row["table_name"] for row in rows]
