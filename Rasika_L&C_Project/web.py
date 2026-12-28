from cargomatch.logging_setup import configure_logging
from cargomatch.web.server import run


def main() -> None:
    configure_logging()
    run()


if __name__ == "__main__":
    main()
