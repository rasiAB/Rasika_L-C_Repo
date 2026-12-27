from cargomatch.console.application import run
from cargomatch.logging_setup import configure_logging


def main() -> None:
    configure_logging()
    run()


if __name__ == "__main__":
    main()
