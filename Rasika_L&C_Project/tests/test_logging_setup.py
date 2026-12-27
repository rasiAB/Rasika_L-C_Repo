import logging
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cargomatch.logging_setup import configure_logging


class LoggingSetupTest(unittest.TestCase):
    def tearDown(self) -> None:
        root = logging.getLogger()
        for handler in list(root.handlers):
            handler.close()
            root.removeHandler(handler)

    def test_info_logs_go_to_the_log_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            log_file = Path(folder) / "cargomatch.log"
            with patch("cargomatch.logging_setup.LOG_FILE", log_file):
                configure_logging()
                logging.getLogger("cargomatch.test").info("saved vehicle")
                for handler in logging.getLogger().handlers:
                    handler.flush()
                contents = log_file.read_text(encoding="utf-8")
                handlers = list(logging.getLogger().handlers)
                self.tearDown()

        self.assertIn("saved vehicle", contents)
        self.assertTrue(handlers)
        self.assertTrue(all(isinstance(handler, logging.FileHandler) for handler in handlers))


if __name__ == "__main__":
    unittest.main()
