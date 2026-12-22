import logging
import sys

logger = logging.getLogger("app")


def main() -> None:
    logging.basicConfig(stream=sys.stdout)
    logger.exception("failed")


if __name__ == "__main__":
    main()
