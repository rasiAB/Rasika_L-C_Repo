import logging

from config import PROJECT_DIR

LOG_FILE = PROJECT_DIR / "cargomatch.log"


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        filename=LOG_FILE,
        filemode="a",
        force=True,
    )
