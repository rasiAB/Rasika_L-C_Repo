import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cargomatch.errors import InvalidSettingError, MissingSettingError, NotFoundError
from config import (
    ENV_FILE,
    PROJECT_DIR,
    find_location,
    load_admin_account,
    load_database_settings,
)

COMPLETE_SETTINGS = {
    "DB_HOST": "localhost",
    "DB_PORT": "5432",
    "DB_NAME": "cargomatch",
    "DB_USER": "cargomatch_user",
    "DB_PASSWORD": "secret",
}

COMPLETE_ADMIN = {
    "ADMIN_NAME": "CargoMatch Admin",
    "ADMIN_PHONE": "9000000001",
    "ADMIN_PASSWORD": "admin123",
}

ENV_FILE_SETTINGS = """
# Sample database settings
DB_HOST=from-file
DB_PORT=5433
DB_NAME=file_db
DB_USER=file_user
DB_PASSWORD=file_secret
"""


class LoadDatabaseSettingsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp_dir = tempfile.TemporaryDirectory()
        self.env_file = Path(self._temp_dir.name) / ".env"

    def tearDown(self) -> None:
        self._temp_dir.cleanup()

    def test_reads_every_database_setting_from_the_environment(self) -> None:
        with patch.dict(os.environ, COMPLETE_SETTINGS, clear=True):
            settings = load_database_settings(self.env_file)

        self.assertEqual(settings.host, "localhost")
        self.assertEqual(settings.port, 5432)
        self.assertEqual(settings.name, "cargomatch")
        self.assertEqual(settings.user, "cargomatch_user")
        self.assertEqual(settings.password, "secret")

    def test_missing_setting_raises_error(self) -> None:
        incomplete = dict(COMPLETE_SETTINGS)
        del incomplete["DB_NAME"]

        with patch.dict(os.environ, incomplete, clear=True):
            with self.assertRaises(MissingSettingError) as raised:
                load_database_settings(self.env_file)

        self.assertEqual(raised.exception.setting_name, "DB_NAME")

    def test_non_numeric_port_raises_error(self) -> None:
        invalid = dict(COMPLETE_SETTINGS)
        invalid["DB_PORT"] = "postgres"

        with patch.dict(os.environ, invalid, clear=True):
            with self.assertRaises(InvalidSettingError) as raised:
                load_database_settings(self.env_file)

        self.assertEqual(raised.exception.setting_name, "DB_PORT")

    def test_out_of_range_port_raises_error(self) -> None:
        invalid = dict(COMPLETE_SETTINGS)
        invalid["DB_PORT"] = "70000"

        with patch.dict(os.environ, invalid, clear=True):
            with self.assertRaises(InvalidSettingError):
                load_database_settings(self.env_file)

    def test_reads_database_settings_from_env_file(self) -> None:
        self.env_file.write_text(ENV_FILE_SETTINGS, encoding="utf-8")

        with patch.dict(os.environ, {}, clear=True):
            settings = load_database_settings(self.env_file)

        self.assertEqual(settings.host, "from-file")
        self.assertEqual(settings.port, 5433)
        self.assertEqual(settings.name, "file_db")
        self.assertEqual(settings.user, "file_user")
        self.assertEqual(settings.password, "file_secret")

    def test_reads_env_file_saved_with_utf8_bom(self) -> None:
        self.env_file.write_text(ENV_FILE_SETTINGS, encoding="utf-8-sig")

        with patch.dict(os.environ, {}, clear=True):
            settings = load_database_settings(self.env_file)

        self.assertEqual(settings.host, "from-file")

    def test_environment_variables_override_env_file(self) -> None:
        self.env_file.write_text(ENV_FILE_SETTINGS, encoding="utf-8")
        override = {"DB_HOST": "from-environment", "DB_PASSWORD": "env_secret"}

        with patch.dict(os.environ, override, clear=True):
            settings = load_database_settings(self.env_file)

        self.assertEqual(settings.host, "from-environment")
        self.assertEqual(settings.password, "env_secret")
        self.assertEqual(settings.name, "file_db")
        self.assertEqual(settings.user, "file_user")

    def test_default_env_file_is_in_the_project_folder(self) -> None:
        self.assertEqual(ENV_FILE, PROJECT_DIR / ".env")
        self.assertEqual(PROJECT_DIR.name, "Rasika_L&C_Project")


class LoadAdminAccountTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp_dir = tempfile.TemporaryDirectory()
        self.env_file = Path(self._temp_dir.name) / ".env"

    def tearDown(self) -> None:
        self._temp_dir.cleanup()

    def test_reads_admin_account_from_the_environment(self) -> None:
        with patch.dict(os.environ, COMPLETE_ADMIN, clear=True):
            admin = load_admin_account(self.env_file)

        self.assertEqual(admin.name, "CargoMatch Admin")
        self.assertEqual(admin.phone, "9000000001")
        self.assertEqual(admin.password, "admin123")


class FindLocationTest(unittest.TestCase):
    def test_finds_location_by_name(self) -> None:
        location = find_location("Pune")

        self.assertEqual(location.name, "Pune")
        self.assertEqual(location.latitude, 18.5204)
        self.assertEqual(location.longitude, 73.8567)

    def test_finds_location_regardless_of_case(self) -> None:
        location = find_location("mumbai")

        self.assertEqual(location.name, "Mumbai")

    def test_unknown_location_raises_error(self) -> None:
        with self.assertRaises(NotFoundError) as raised:
            find_location("Delhi")

        self.assertEqual(raised.exception.name, "Delhi")


if __name__ == "__main__":
    unittest.main()
